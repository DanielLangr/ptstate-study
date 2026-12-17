#!/usr/bin/env python3
"""Runs a campaign: every task in every condition with every model configuration, several times.

Usage:
  run_campaign.py --out DIR --tasks T0,T1 --runs 2 [options]
  run_campaign.py --out DIR --grade-only          grade the finished runs of DIR that have no grade yet

The campaign can be interrupted and started again with the same arguments: finished runs are kept, the
plan (order of the runs, seed) is read from DIR/plan.json. Output in DIR:

  plan.json     arguments, seed, and the order of the runs of each configuration
  meta.yaml     machine, images, commits (tools/meta.sh, plus the settings of the campaign)
  runs/<id>/    one directory per run (see run_one.py); a run that failed for a reason of the
                infrastructure is moved to runs/<id>.infra-<n>/ and repeated
  runs.csv      one row per run: status, time, tokens, cost, use of the guidelines, grading
  campaign.log  what the runner did

Order: for each configuration, the runs are ordered in rounds; round r contains run r of every task and
condition in random order (seeded), so that the conditions are interleaved and an interrupted campaign is
balanced. Each configuration has its own number of parallel runs.
"""

import argparse
import csv
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import common

FINAL = ("completed", "timeout", "agent_error")
CSV_FIELDS = ["run_id", "config", "task", "condition", "rep", "order", "status", "attempts", "start", "wall_s",
              "num_turns", "tokens_input", "tokens_output", "tokens_cache_creation", "tokens_cache_read",
              "tokens_total", "cost_usd", "model", "effort", "cli_version", "skills_loaded", "guideline_files_read",
              "guidelines_used", "files_changed", "graded", "portable_success", "local_success", "cells_passed",
              "cells_total", "first_grading_portable_success"]


class Campaign:
    def __init__(self, args):
        self.a = args
        self.out = os.path.abspath(args.out)
        self.runs_dir = os.path.join(self.out, "runs")
        os.makedirs(self.runs_dir, exist_ok=True)
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.spent = 0.0
        self.attempts = {}
        self.not_started = {}
        self.logf = open(os.path.join(self.out, "campaign.log"), "a")
        self.tunnel = None
        self.gateway = None
        self.gateway_lock = threading.Lock()
        self.qwen_key = None
        self.qwen_url = args.qwen_url
        self.stop_time = parse_stop_at(args.stop_at) if args.stop_at else None
        self.grader_pool = None if args.no_grade else ThreadPoolExecutor(max_workers=args.grade_parallel)
        self.grade_futures = []

    def log(self, msg):
        line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        with self.lock:
            self.logf.write(line + "\n")
            self.logf.flush()
        print(line, flush=True)

    # ---- plan ----

    def plan(self):
        path = os.path.join(self.out, "plan.json")
        a = self.a
        if os.path.exists(path):
            with open(path) as f:
                plan = json.load(f)
            self.log(f"resuming the campaign (seed {plan['seed']})")
            # The settings of the runs are those of the plan, whatever the arguments of this start say.
            a.timeout, a.effort_qwen, a.env = plan["time_limit_s"], plan["effort_qwen"], plan["extra_env"]
            a.thinking_budget_qwen = plan.get("thinking_budget_qwen")
            a.effort_sonnet = None if plan["effort_sonnet"].startswith("(") else plan["effort_sonnet"]
            return plan
        seed = a.seed if a.seed is not None else random.SystemRandom().randrange(2 ** 31)
        rng = random.Random(seed)
        plan = {"seed": seed, "created": common.now_iso(), "tasks": a.tasks, "conditions": a.conditions,
                "configs": a.configs, "runs": a.runs, "time_limit_s": a.timeout, "effort_qwen": a.effort_qwen,
                "thinking_budget_qwen": a.thinking_budget_qwen,
                "effort_sonnet": a.effort_sonnet or "(default of the CLI)", "extra_env": a.env or [],
                "order": {}}
        for config in a.configs:
            order = []
            for rep in range(1, a.runs + 1):
                block = [(t, c) for t in a.tasks for c in a.conditions]
                rng.shuffle(block)
                order += [{"run_id": f"{config}-{t}-{c}-{rep}", "config": config, "task": t, "condition": c,
                           "rep": rep} for t, c in block]
            for i, r in enumerate(order):
                r["order"] = i + 1
            plan["order"][config] = order
        with open(path, "w") as f:
            json.dump(plan, f, indent=1)
            f.write("\n")
        return plan

    # ---- state of a run ----

    def record(self, run_id):
        try:
            with open(os.path.join(self.runs_dir, run_id, "run.json")) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return None

    def grade_of(self, run_id):
        try:
            with open(os.path.join(self.runs_dir, run_id, "grade", "result.json")) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return None

    def first_grade_of(self, run_id):
        """The first grading of a run that was graded again (see regrade), else None."""
        try:
            with open(os.path.join(self.runs_dir, run_id, "grade.first", "result.json")) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return None

    def previous_attempts(self, run_id):
        return len([d for d in os.listdir(self.runs_dir) if d.startswith(run_id + ".infra-")])

    def write_csv(self, plan):
        rows = []
        for config in plan["configs"]:
            for r in plan["order"][config]:
                rec = self.record(r["run_id"]) or {}
                grade = self.grade_of(r["run_id"])
                tok = rec.get("tokens", {})
                rows.append({
                    **{k: r[k] for k in ("run_id", "config", "task", "condition", "rep", "order")},
                    "status": rec.get("status") or self.not_started.get(r["run_id"], "not_run"),
                    "attempts": self.previous_attempts(r["run_id"]) + (1 if rec else 0),
                    "start": rec.get("start", ""), "wall_s": rec.get("wall_s", ""),
                    "num_turns": rec.get("num_turns", ""),
                    **{f"tokens_{k}": tok.get(k, "") for k in ("input", "output", "cache_creation", "cache_read",
                                                             "total")},
                    "cost_usd": rec.get("cost_usd", ""), "model": rec.get("model", ""),
                    "effort": rec.get("effort", ""), "cli_version": rec.get("cli_version", ""),
                    "skills_loaded": " ".join(rec.get("skills_loaded", [])),
                    "guideline_files_read": " ".join(rec.get("guideline_files_read", [])),
                    "guidelines_used": rec.get("guidelines_used", ""),
                    "files_changed": len(rec.get("files_added", [])) + len(rec.get("files_changed", []))
                    + len(rec.get("files_deleted", [])) if rec else "",
                    "graded": grade is not None,
                    "first_grading_portable_success": (self.first_grade_of(r["run_id"]) or {}).get(
                        "portable_success", ""),
                    **{k: (grade or {}).get(k, "") for k in ("portable_success", "local_success", "cells_passed",
                                                            "cells_total")},
                })
        tmp = os.path.join(self.out, "runs.csv.tmp")
        with self.lock:
            with open(tmp, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
                w.writeheader()
                w.writerows(rows)
            os.replace(tmp, os.path.join(self.out, "runs.csv"))

    # ---- running ----

    def may_start(self, config):
        if self.stop.is_set():
            return "interrupted"
        if self.stop_time is not None and time.time() >= self.stop_time:
            return "stop_time"
        if config == "sonnet" and self.a.budget_usd is not None:
            with self.lock:
                if self.spent >= self.a.budget_usd:
                    return "budget"
        return None

    def run_one(self, r):
        a = self.a
        run_dir = os.path.join(self.runs_dir, r["run_id"])
        if a.dry_run:
            return fake_run(run_dir, r, a, self.previous_attempts(r["run_id"]))
        return common.run_agent(
            run_dir, task=r["task"], condition=r["condition"], config=r["config"], tasks_root=a.tasks_root,
            guidelines=a.guidelines, timeout=a.timeout,
            effort=a.effort_qwen if r["config"] == "qwen" else a.effort_sonnet, api_settings=a.api_settings,
            qwen_url=self.qwen_url, qwen_key=self.qwen_key, extra_env=parse_env(a.env),
            labels={"rep": r["rep"], "order": r["order"]}, gateway=self.gateway, log=self.log)

    def start_gateway(self, plan):
        """Starts the gateway of the sandbox network: the hosts of the hosted model and a relay to the
        self-hosted server are all that the agent containers can reach."""
        allow, relays, secrets = [], {}, []
        if "sonnet" in plan["configs"]:
            env, secrets, _ = common.sonnet_env(self.a.api_settings)
            allow = common.model_hosts(env)
        if "qwen" in plan["configs"]:
            relays[common.TUNNEL_PORT] = common.host_port(self.qwen_url)
        self.gateway = common.Gateway(allow=allow, relays=relays, log_path=os.path.join(self.out, "gateway.log"),
                                      scrub=common.Scrubber(secrets),
                                      thinking_budget=plan.get("thinking_budget_qwen"))
        self.gateway.start()
        self.log("gateway of the sandbox network started")

    def ensure_gateway(self):
        if self.gateway is None:
            return
        with self.gateway_lock:
            if not self.gateway.alive():
                self.log("gateway not running; starting it again")
                self.gateway.save_log()
                self.gateway.start()

    def ensure_server(self):
        """Waits until the self-hosted server answers; returns False if the campaign has to stop first."""
        if self.a.dry_run:
            return True
        while True:
            if self.may_start("qwen"):
                return False
            if self.tunnel is not None:
                until = min(time.time() + 600, self.stop_time or float("inf"))
                if self.tunnel.ensure(self.qwen_key, wait_until=until, log=lambda m: self.log("qwen: " + m)):
                    return True
            else:
                ok, why = common.health_check(self.qwen_url, self.qwen_key)
                if ok:
                    return True
                self.log(f"qwen: server not reachable ({why}); waiting")
                time.sleep(60)

    def worker(self, config, queue, plan):
        while True:
            with self.lock:
                r = queue.pop(0) if queue else None
            if r is None:
                return
            run_id = r["run_id"]
            try:
                rec = self.record(run_id)
                if rec and rec.get("status") in FINAL:
                    self.submit_grade(r, plan)
                    continue
                why = self.may_start(config)
                if why is None and config == "qwen" and not self.ensure_server():
                    why = self.may_start(config) or "server"
                if why is not None:
                    self.not_started[run_id] = f"not_run ({why})"
                    continue
                run_dir = os.path.join(self.runs_dir, run_id)
                if os.path.exists(run_dir):  # an unfinished or failed attempt of an earlier start
                    n = self.previous_attempts(run_id) + 1
                    os.rename(run_dir, f"{run_dir}.infra-{n}")
                if self.previous_attempts(run_id) > self.a.max_infra_retries:
                    self.not_started[run_id] = "not_run (infrastructure, retries exhausted)"
                    self.log(f"{run_id}: given up after {self.previous_attempts(run_id)} failed attempts")
                    continue
                self.ensure_gateway()
                self.log(f"{run_id}: start")
                rec = self.run_one(r)
                cost = rec.get("cost_usd") or 0.0
                if config == "sonnet":
                    with self.lock:
                        self.spent += cost
                self.log(f"{run_id}: {rec['status']} in {rec.get('wall_s')} s, {rec.get('num_turns')} turns, "
                         f"{rec.get('tokens', {}).get('total')} tokens, cost {cost:.2f}"
                         + (f" (sonnet total {self.spent:.2f})" if config == "sonnet" else ""))
                if rec["status"] == "infra_error":
                    n = self.previous_attempts(run_id) + 1
                    os.rename(run_dir, f"{run_dir}.infra-{n}")
                    pause = min(self.a.infra_backoff * 2 ** (n - 1), 900)
                    self.log(f"{run_id}: infrastructure failure {n} ({rec.get('result_text', '')[:120]!r}); "
                             f"again after {pause:.0f} s")
                    self.stop.wait(pause)
                    with self.lock:
                        queue.insert(0, r)
                else:
                    self.submit_grade(r, plan)
            except BaseException as e:  # one run must never end the campaign
                self.log(f"{run_id}: error of the runner: {type(e).__name__}: {e}")
                self.not_started[run_id] = f"runner_error ({type(e).__name__})"
                if isinstance(e, KeyboardInterrupt):
                    self.stop.set()
            finally:
                try:
                    self.write_csv(plan)
                except Exception as e:
                    self.log(f"runs.csv: {type(e).__name__}: {e}")

    # ---- grading ----

    def submit_grade(self, r, plan):
        if self.grader_pool is None or self.grade_of(r["run_id"]) is not None:
            return
        self.grade_futures.append(self.grader_pool.submit(self.grade, r, plan))

    def grade(self, r, plan):
        run_id = r["run_id"]
        try:
            if self.a.dry_run:
                os.makedirs(os.path.join(self.runs_dir, run_id, "grade"), exist_ok=True)
                with open(os.path.join(self.runs_dir, run_id, "grade", "result.json"), "w") as f:
                    json.dump({"portable_success": False, "local_success": True, "cells_passed": 1,
                               "cells_total": 2}, f)
                res = True
            else:
                res = common.grade_run(os.path.join(self.runs_dir, run_id), r["task"], self.a.grader,
                                       self.a.grade_timeout)
            self.log(f"{run_id}: " + ("graded" if res is not None else "grading did not complete (see grade.log)"))
            self.write_csv(plan)
        except Exception as e:
            self.log(f"{run_id}: grading: {type(e).__name__}: {e}")

    def regrade(self, plan):
        """Second grading of the runs whose failures may come from the load of the machine: runs with a
        failed cell of the reference set in which a run of the hidden programs hit its time limit. Done
        one by one when nothing else of the campaign runs; the first grading is kept as grade.first/."""
        if self.a.no_regrade or self.a.dry_run:
            return
        for config in plan["configs"]:
            for r in plan["order"][config]:
                run_dir = os.path.join(self.runs_dir, r["run_id"])
                grade = self.grade_of(r["run_id"])
                if grade is None or os.path.exists(os.path.join(run_dir, "grade.first")):
                    continue
                timed_out = set(grade.get("timeouts_retried", [])) | set(grade.get("timeouts_not_retried", []))
                suspect = sorted(timed_out & set(grade.get("reference_failed", [])))
                if not suspect:
                    continue
                self.log(f"{r['run_id']}: {len(suspect)} failed cells of the reference set with runs at the "
                         "time limit; grading again")
                os.rename(os.path.join(run_dir, "grade"), os.path.join(run_dir, "grade.first"))
                os.replace(os.path.join(run_dir, "grade.log"), os.path.join(run_dir, "grade.first.log"))
                self.grade(r, plan)

    # ---- main ----

    def main(self):
        a = self.a
        plan = self.plan()
        if a.grade_only:
            for config in plan["configs"]:
                for r in plan["order"][config]:
                    rec = self.record(r["run_id"])
                    if rec and rec.get("status") in FINAL:
                        self.submit_grade(r, plan)
            self.grader_pool.shutdown(wait=True)
            self.regrade(plan)
            self.write_csv(plan)
            return
        if "qwen" in plan["configs"] and not a.dry_run:
            if a.ssh_host:
                self.tunnel = common.Tunnel(a.ssh_host, a.remote_dir, a.tunnel_bind)
                self.qwen_key = self.tunnel.read_key()
                self.qwen_url = self.tunnel.url
            elif a.qwen_url:
                self.qwen_key = os.environ.get("LLM_API_KEY", "")
            else:
                sys.exit("error: the configuration qwen needs --ssh-host or --qwen-url (with LLM_API_KEY)")
        if a.network == "restricted" and not a.dry_run:
            self.start_gateway(plan)
        self.write_meta(plan)
        # Cost of the runs of an earlier start counts for the budget.
        for d in os.listdir(self.runs_dir):
            if d.startswith("sonnet-"):
                try:
                    with open(os.path.join(self.runs_dir, d, "run.json")) as f:
                        self.spent += json.load(f).get("cost_usd") or 0.0
                except (OSError, json.JSONDecodeError):
                    pass
        signal.signal(signal.SIGINT, lambda *_: (self.stop.set(), self.log("interrupted: no new runs")))
        signal.signal(signal.SIGTERM, lambda *_: (self.stop.set(), self.log("terminated: no new runs")))
        threads = []
        for config in plan["configs"]:
            queue = list(plan["order"][config])
            n = a.parallel_sonnet if config == "sonnet" else a.parallel_qwen
            for _ in range(max(1, n)):
                th = threading.Thread(target=self.worker, args=(config, queue, plan))
                th.start()
                threads.append(th)
        try:
            for th in threads:
                th.join()
        finally:
            if self.gateway is not None:
                self.gateway.stop()
            if self.tunnel is not None:
                self.tunnel.stop()
        if self.grader_pool is not None:
            self.grader_pool.shutdown(wait=True)
            self.regrade(plan)
        self.write_csv(plan)
        with open(os.path.join(self.out, "runs.csv")) as f:
            rows = list(csv.DictReader(f))
        counts = {}
        for row in rows:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        self.log(f"campaign ended: {counts}; cost of the sonnet runs {self.spent:.2f} USD")

    def write_meta(self, plan):
        path = os.path.join(self.out, "meta.yaml")
        if os.path.exists(path):
            return
        a = self.a
        meta_sh = os.path.join(common.ROOT, "tools", "meta.sh")
        cmd = "agent-eval/harness/run_campaign.py " + " ".join(a.argv_for_meta)
        try:
            subprocess.run([meta_sh, "e10", self.out, cmd], check=True, timeout=300)
        except (OSError, subprocess.SubprocessError) as e:
            self.log(f"meta.sh failed ({e}); writing a minimal meta.yaml")
            with open(path, "w") as f:
                f.write(f"experiment: e10\ndate: {datetime.now().strftime('%Y-%m-%d')}\n")
        eng = common.engine()
        version = ""
        if not a.dry_run:
            try:
                version = subprocess.run([eng, "run", "--rm", common.IMAGE, "claude", "--version"],
                                         capture_output=True, text=True, timeout=120).stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                pass
        with open(path, "a") as f:
            f.write("agent_eval:\n")
            f.write(f"  agent_image: {common.IMAGE}\n  agent_image_id: {common.image_id(eng)}\n")
            # Tasks with an image of their own (the image of every run is also in its run.json).
            own = {t: common.task_image(a.tasks_root, t) for t in a.tasks}
            own = {t: i for t, i in own.items() if i != common.IMAGE}
            if own:
                f.write("  agent_images_of_tasks:\n")
                for t, i in sorted(own.items()):
                    f.write(f"    {t}: {{image: {i}, id: \"{common.image_id(eng, i)}\"}}\n")
            f.write(f"  agent_cli: \"{version}\"\n")
            f.write(f"  guidelines_commit: {common.git_commit_of(a.guidelines)}\n")
            f.write(f"  seed: {plan['seed']}\n  runs_per_cell: {plan['runs']}\n")
            f.write(f"  tasks: [{', '.join(plan['tasks'])}]\n  conditions: [{', '.join(plan['conditions'])}]\n")
            f.write(f"  time_limit_s: {plan['time_limit_s']}\n")
            f.write("  configurations:\n")
            for config in plan["configs"]:
                if config == "sonnet":
                    f.write(f"    - name: sonnet\n      model: {common.SONNET_MODEL}\n"
                            f"      effort: \"{plan['effort_sonnet']}\"\n      parallel_runs: {a.parallel_sonnet}\n"
                            f"      budget_usd: {a.budget_usd if a.budget_usd is not None else 'none'}\n")
                else:
                    f.write(f"    - name: qwen\n      model: {common.QWEN_MODEL}\n"
                            f"      effort: \"{plan['effort_qwen']}\"\n      parallel_runs: {a.parallel_qwen}\n"
                            f"      thinking_budget_tokens: {plan.get('thinking_budget_qwen') or 'none'}\n")
            f.write(f"  extra_env: {json.dumps(plan['extra_env'])}\n")
            f.write(f"  network: {a.network}\n")
            f.write(f"  stop_at: \"{a.stop_at or ''}\"\n  dry_run: {'true' if a.dry_run else 'false'}\n")


def parse_stop_at(text):
    """HH:MM (the next time the clock shows it) -> time.time() value."""
    hh, mm = (int(x) for x in text.split(":"))
    now = datetime.now()
    t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if t <= now:
        t += timedelta(days=1)
    return t.timestamp()


def parse_env(items):
    env = {}
    for item in items or []:
        k, _, v = item.partition("=")
        env[k] = v
    return env


def fake_run(run_dir, r, a, earlier_attempts):
    """Stands in for the agent with --dry-run: no container, no model. FAKE_INFRA=n makes the first n
    attempts of every run fail for a reason of the infrastructure; FAKE_COST is the cost of a run."""
    os.makedirs(run_dir)
    time.sleep(float(os.environ.get("FAKE_SLEEP", "0.05")))
    infra = earlier_attempts < int(os.environ.get("FAKE_INFRA", "0"))
    rec = {"run_id": r["run_id"], "task": r["task"], "condition": r["condition"], "config": r["config"],
           "rep": r["rep"], "order": r["order"], "status": "infra_error" if infra else "completed",
           "start": common.now_iso(), "wall_s": 0.1, "num_turns": 1, "result_text": "API Error: 503" if infra else "",
           "tokens": {"input": 1, "output": 1, "cache_creation": 0, "cache_read": 0, "total": 2},
           "cost_usd": 0.0 if infra else float(os.environ.get("FAKE_COST", "1.0")), "skills_loaded": [],
           "guideline_files_read": [], "guidelines_used": False, "files_added": [], "files_changed": [],
           "files_deleted": [], "model": "fake", "effort": "", "cli_version": "fake"}
    os.makedirs(os.path.join(run_dir, "workspace"))
    with open(os.path.join(run_dir, "run.json"), "w") as f:
        json.dump(rec, f, indent=1)
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="directory of the campaign, e.g. results/e10/<date>-<machine>")
    ap.add_argument("--tasks", default="", help="comma-separated task names")
    ap.add_argument("--conditions", default=",".join(common.CONDITIONS))
    ap.add_argument("--configs", default=",".join(common.CONFIGS))
    ap.add_argument("--runs", type=int, default=2, help="runs per task, condition, and configuration")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--parallel-sonnet", type=int, default=3)
    ap.add_argument("--parallel-qwen", type=int, default=1)
    ap.add_argument("--budget-usd", type=float, default=None,
                    help="no new sonnet run once the reported cost of the sonnet runs reaches this")
    ap.add_argument("--stop-at", default=None, metavar="HH:MM", help="no new run after this time of day")
    ap.add_argument("--timeout", type=int, default=1800, help="time limit of a run in seconds")
    ap.add_argument("--effort-qwen", default="medium")
    ap.add_argument("--thinking-budget-qwen", type=int, default=None, metavar="TOKENS",
                    help="limit of the reasoning of every response of the self-hosted model (restricted network)")
    ap.add_argument("--effort-sonnet", default=None)
    ap.add_argument("--env", action="append", metavar="NAME=VALUE", help="additional variable for the CLI")
    ap.add_argument("--max-infra-retries", type=int, default=5)
    ap.add_argument("--infra-backoff", type=float, default=30.0, help="seconds before the first repetition")
    ap.add_argument("--tasks-root", default=common.DEFAULT_TASKS)
    ap.add_argument("--guidelines", default=common.DEFAULT_GUIDELINES)
    ap.add_argument("--grader", default=common.DEFAULT_GRADER)
    ap.add_argument("--grade-parallel", type=int, default=2)
    ap.add_argument("--grade-timeout", type=int, default=7200)
    ap.add_argument("--no-grade", action="store_true")
    ap.add_argument("--grade-only", action="store_true")
    ap.add_argument("--no-regrade", action="store_true",
                    help="no second grading of runs whose failed cells had runs at the time limit")
    ap.add_argument("--api-settings", default="~/.claude/settings.foundry.json")
    ap.add_argument("--ssh-host", default=os.environ.get("LLM_SSH_HOST"))
    ap.add_argument("--remote-dir", default="llm")
    ap.add_argument("--tunnel-bind", default=None)
    ap.add_argument("--qwen-url", default=None)
    ap.add_argument("--network", choices=["restricted", "open"], default="restricted",
                    help="restricted: the agent containers reach only the model (default); open: default network")
    ap.add_argument("--dry-run", action="store_true", help="no agent and no grader; tests the runner itself")
    args = ap.parse_args()
    args.argv_for_meta = common.argv_for_record(sys.argv[1:])
    for name in ("tasks", "conditions", "configs"):
        setattr(args, name, [x for x in getattr(args, name).split(",") if x])
    args.tasks_root = os.path.abspath(args.tasks_root)
    args.guidelines = os.path.abspath(args.guidelines)
    for c in args.conditions:
        if c not in common.CONDITIONS:
            sys.exit(f"error: unknown condition {c}")
    for c in args.configs:
        if c not in common.CONFIGS:
            sys.exit(f"error: unknown configuration {c}")
    if not args.tasks and not os.path.exists(os.path.join(args.out, "plan.json")):
        sys.exit("error: --tasks is required for a new campaign")
    if args.grade_only and args.no_grade:
        sys.exit("error: --grade-only and --no-grade exclude each other")
    Campaign(args).main()


if __name__ == "__main__":
    main()
