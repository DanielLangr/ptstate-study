#!/usr/bin/env python3
"""Runs the agent once on one task in one condition with one model configuration.

Usage:
  run_one.py --task T1 --condition guidelines --config sonnet --run-dir DIR [options]

The run directory must not exist. It receives:

  input/            the initial workspace (task files plus the files of the condition) and statement.md
  workspace/        the final workspace (without .git)
  transcript.jsonl  the stream-json output of the CLI
  stderr.txt        the standard error output of the CLI
  diff.patch        what the agent changed (new, changed, and deleted files)
  run.json          the record of the run (see README.md)
  grade/            the result of the grader (unless --no-grade)

Configurations:
  sonnet  the hosted model, with the API access of a Claude Code settings file (--api-settings)
  qwen    the self-hosted model (model-server/): either --ssh-host (the tunnel is started and the key is
          read over SSH) or --qwen-url with the key in the environment variable LLM_API_KEY
"""

import argparse
import json
import os
import sys

import common


def parse_env(items):
    env = {}
    for item in items or []:
        if "=" not in item:
            sys.exit(f"error: --env needs NAME=VALUE, got {item}")
        k, v = item.split("=", 1)
        env[k] = v
    return env


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", required=True)
    ap.add_argument("--condition", required=True, choices=common.CONDITIONS)
    ap.add_argument("--config", required=True, choices=common.CONFIGS)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tasks-root", default=common.DEFAULT_TASKS)
    ap.add_argument("--guidelines", default=common.DEFAULT_GUIDELINES)
    ap.add_argument("--grader", default=common.DEFAULT_GRADER)
    ap.add_argument("--timeout", type=int, default=1800, help="time limit of the agent in seconds")
    ap.add_argument("--effort", default=None, help="reasoning effort (default: qwen medium, sonnet the CLI's)")
    ap.add_argument("--api-settings", default="~/.claude/settings.foundry.json")
    ap.add_argument("--ssh-host", default=os.environ.get("LLM_SSH_HOST"),
                    help="SSH name of the login node in front of the self-hosted server")
    ap.add_argument("--remote-dir", default="llm")
    ap.add_argument("--tunnel-bind", default=None, help="local address of the tunnel (default: detected)")
    ap.add_argument("--qwen-url", default=None, help="address of a server that is already reachable")
    ap.add_argument("--env", action="append", metavar="NAME=VALUE", help="additional variable for the CLI")
    ap.add_argument("--network", choices=["restricted", "open"], default="restricted",
                    help="restricted: the container reaches only the model (default); open: default network")
    ap.add_argument("--thinking-budget", type=int, default=None, metavar="TOKENS",
                    help="qwen with the restricted network: limit of the reasoning of every response")
    ap.add_argument("--no-grade", action="store_true")
    args = ap.parse_args()
    if args.thinking_budget and (args.config != "qwen" or args.network != "restricted"):
        sys.exit("error: --thinking-budget needs the configuration qwen and the restricted network")

    run_dir = os.path.abspath(args.run_dir)
    if os.path.exists(run_dir):
        sys.exit(f"error: {run_dir} exists")
    qwen_url = qwen_key = None
    tunnel = None
    if args.config == "qwen":
        if args.qwen_url:
            qwen_url, qwen_key = args.qwen_url, os.environ.get("LLM_API_KEY", "")
        elif args.ssh_host:
            tunnel = common.Tunnel(args.ssh_host, args.remote_dir, args.tunnel_bind)
            qwen_key = tunnel.read_key()
            qwen_url = tunnel.url
            if not tunnel.ensure(qwen_key, wait_until=None, log=lambda m: print(m, file=sys.stderr)):
                sys.exit("error: the server is not reachable")
        else:
            sys.exit("error: the configuration qwen needs --ssh-host or --qwen-url (with LLM_API_KEY)")
        ok, why = common.health_check(qwen_url, qwen_key)
        if not ok:
            sys.exit(f"error: the server is not ready: {why}")
    gateway = None
    if args.network == "restricted":
        if args.config == "qwen":
            gateway = common.Gateway(relays={common.TUNNEL_PORT: common.host_port(qwen_url)},
                                     thinking_budget=args.thinking_budget)
        else:
            env, secrets, _ = common.sonnet_env(args.api_settings)
            gateway = common.Gateway(allow=common.model_hosts(env), scrub=common.Scrubber(secrets))
        gateway.start()
    try:
        rec = common.run_agent(run_dir, gateway=gateway, task=args.task, condition=args.condition, config=args.config,
                               tasks_root=os.path.abspath(args.tasks_root),
                               guidelines=os.path.abspath(args.guidelines), timeout=args.timeout,
                               effort=args.effort, api_settings=args.api_settings, qwen_url=qwen_url,
                               qwen_key=qwen_key, extra_env=parse_env(args.env))
    finally:
        if gateway is not None:
            gateway.log_path = os.path.join(run_dir, "gateway.log") if os.path.isdir(run_dir) else None
            gateway.stop()
        if tunnel is not None:
            tunnel.stop()
    grade = None
    if not args.no_grade and rec["status"] in ("completed", "timeout", "agent_error"):
        grade = common.grade_run(run_dir, args.task, args.grader)
    summary = {k: rec[k] for k in ("run_id", "task", "condition", "config", "status", "wall_s", "num_turns",
                                   "tokens", "cost_usd", "skills_loaded", "guideline_files_read")}
    if grade is not None:
        summary["grade"] = {k: grade.get(k) for k in ("portable_success", "local_success", "cells_passed",
                                                      "cells_total")}
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
