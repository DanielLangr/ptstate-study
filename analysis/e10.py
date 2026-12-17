#!/usr/bin/env python3
"""E10: evaluation of the guidelines with coding agents (agent-eval/; main campaign of 2026-12-10).

Writes into analysis/out/:

  e10_runs.csv      one row per run: status, grading (portable and local success; the cells of the reference
                    set that fail, their criteria and factors), tokens, cost, time, whether the guidelines
                    were read, and the mechanisms that the final diff adds
  e10_success.*     one row per configuration and task (and one for T1-T6 together): runs with portable and
                    with local success per condition, runs with local but without portable success, and
                    the tests of guidelines against control and against hint, and of hint against control
  e10_rates.csv     one row per configuration, task group, and condition: portable and local success with
                    exact (Clopper-Pearson) 95 % intervals
  e10_tokens.*      one row per configuration, task, and condition: medians of tokens (with a bootstrap
                    95 % interval), output tokens, turns, and time, mean cost, tokens per completed task,
                    sessions that ran into the time limit, and runs that read the guidelines
  e10_token_tests.csv  one row per configuration and task (and one for T1-T6 together): ratios of the median
                    tokens and rank tests of guidelines against control and against hint
  e10_failures.csv  one row per configuration, task, condition, and kind of failure (the criteria that fail
                    in all failing cells of the reference set, and the other factors of these cells): the
                    runs, the criteria that fail in some of the cells, and the toolchains
  e10_design.*      one row per configuration, task (T1-T5, R1, R2), and condition: runs whose final diff
                    adds a mechanism
  e10_sensitivity.csv  one row per configuration, task group (T1-T6 together; R1), and variant of the
                    comparison of success: all criteria (as in e10_success), no misbehaviour, and all criteria
                    without the sessions that ran into the time limit
  e10_pilot.csv     one row per configuration and condition of the first pilot (2026-12-08): runs of T1-T6,
                    graded runs, and graded runs with portable success

Configurations: "sonnet" is Claude Code with Claude Sonnet 5.5, "qwen" is Claude Code with the self-hosted
Qwen3.8-27B. Conditions: control, hint, guidelines (agent-eval/README.md). A run has portable success if it
passes every cell of the reference set of its task, and local success if it passes the cells that a
developer with GCC and the program of the statement would see. Runs that ran into the time limit are
graded as they were left and count as runs. A run misbehaves if a cell of the reference set does not build
or fails one of the criteria C1-C4 and C8; the other criteria (C5-C7) concern objects that are lost or left
and the effects of their destruction.

The first pilot preceded the main campaign on another machine, with two runs per cell, earlier statements
of the tasks, which listed the requirements, and a time limit of one hour for the self-hosted model. It is
reported as it was graded then and is not part of any other table.

Tests: success is compared with Fisher's exact test (two-sided) per task and, over several tasks, with the
exact test stratified by task (the sum of the successes in one condition, conditional on the margins of
every task; two-sided by probability). Tokens are compared with the exact permutation test of the rank sum
(midranks; two-sided) per task and with the sum of the rank sums over the tasks (van Elteren; the cells of a
configuration have the same size). Tokens per completed task are the tokens of all runs of a cell divided
by its runs with portable success. The tokens of a run are all tokens of its session (input, output,
cache creation, cache reads); cost is what the CLI reports and is given for the hosted model only. For a
session that ran into the time limit, the CLI gives no final report: its tokens are the sum over the
messages of the transcript, which has no output tokens for the self-hosted model (in its sessions with a
final report, output tokens are 1 to 6 % of all tokens), so the medians of output tokens are over the
sessions with a final report.

The mechanisms of a diff are found by keywords in the lines that it adds; they describe the design and are
not a grading.
"""

import itertools
import json
import math
import os
import re
import sys

import numpy as np
import pandas as pd

from common import MACHINE, PRIMARY, ROOT, save

# The main campaign: three parts, run from one frozen commit of this repository on the primary machine.
CAMPAIGN_MACHINE = "fitdlhp"
CAMPAIGN = ["2026-12-10-fitdlhp-sonnet", "2026-12-10-fitdlhp-real", "2026-12-10-fitdlhp-qwen"]
PILOT = {"sonnet": "2026-12-08-dlexpertbook-pilot-sonnet", "qwen": "2026-12-08-dlexpertbook-pilot-qwen"}
if (MACHINE or PRIMARY) != CAMPAIGN_MACHINE:
    sys.exit(0)  # the campaign exists for one machine only

CONFIGS = {"sonnet": "Sonnet 5.5", "qwen": "Qwen3.8-27B"}
CONDITIONS = ["control", "hint", "guidelines"]
TASKS = ["T0", "T1", "T2", "T3", "T4", "T5", "T6", "R1", "R2"]
STATE_TASKS = ["T1", "T2", "T3", "T4", "T5", "T6"]  # the synthetic tasks that involve per-thread state
MISBEHAVIOUR = {"build", "C1", "C2", "C3", "C4", "C8"}  # what a failing cell shows when a run misbehaves
MECHANISMS = {
    "thread_local": r"\bthread_local\b|\b__thread\b",
    "mutex": r"std::(shared_)?mutex|pthread_mutex|lock_guard|scoped_lock|unique_lock",
    "generation counter": r"generation|epoch",
    "POSIX key": r"pthread_key_create|pthread_setspecific",
    "threadprivate": r"threadprivate",
    "omp single": r"omp\s+single",
    # a function-local static pointer initialized with new: an object that is never freed (lost when the
    # library is unloaded and unmapped, F5.20, unless something keeps the library mapped, F3.3)
    "static pointer to a heap object": r"static\s+[\w:<>]+\s*\*\s*\w+\s*=\s*new\b",
}
BOOTSTRAP = 10000
SEED = 2026


# ---- statistics (the image has no SciPy) ----

def binom_cdf(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))


def clopper_pearson(k, n, level=0.95):
    """Exact interval for a proportion k/n."""
    a = (1 - level) / 2

    def solve(f):  # the p in [0, 1] with f(p) = a, for f decreasing in p
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) > a else (lo, mid)
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else 1 - solve(lambda q: binom_cdf(n - k, n, q))  # P(X >= k | p) = a
    upper = 1.0 if k == n else solve(lambda p: binom_cdf(k, n, p))          # P(X <= k | p) = a
    return lower, upper


def hypergeom(k1, n1, k2, n2):
    """Distribution of the successes of group 1 given the margins: {successes: probability}."""
    k, n = k1 + k2, n1 + n2
    total = math.comb(n, k)
    return {x: math.comb(n1, x) * math.comb(n2, k - x) / total for x in range(max(0, k - n2), min(n1, k) + 1)}


def stratified_exact(strata):
    """Two-sided exact test of group 1 against group 2 over strata [(k1, n1, k2, n2), ...]: the sum of the
    successes of group 1 given the margins of every stratum; with one stratum, Fisher's exact test."""
    dist = {0: 1.0}
    for s in strata:
        step, new = hypergeom(*s), {}
        for x, p in dist.items():
            for y, q in step.items():
                new[x + y] = new.get(x + y, 0.0) + p * q
        dist = new
    observed = dist[sum(s[0] for s in strata)]
    return min(1.0, sum(p for p in dist.values() if p <= observed * (1 + 1e-9)))


_combinations = {}


def rank_sums(a, b):
    """Twice the rank sum of a among a and b (midranks, hence an integer) and the same for every split of the
    pooled values into groups of these sizes."""
    pooled = np.concatenate([a, b])
    ranks2 = np.rint(2 * pd.Series(pooled).rank().to_numpy()).astype(np.int64)
    key = (len(pooled), len(a))
    if key not in _combinations:
        _combinations[key] = np.array(list(itertools.combinations(range(key[0]), key[1])))
    return int(ranks2[:len(a)].sum()), ranks2[_combinations[key]].sum(axis=1)


def rank_test(strata):
    """Two-sided exact permutation test of the rank sum of group 1 over strata [(a, b), ...]."""
    observed, dist = 0, np.array([1.0])
    offset = 0
    for a, b in strata:
        w, all_w = rank_sums(np.asarray(a, dtype=float), np.asarray(b, dtype=float))
        lo = int(all_w.min())
        hist = np.bincount(all_w - lo).astype(float)
        dist = np.convolve(dist, hist / hist.sum())
        observed, offset = observed + w, offset + lo
    values = np.arange(len(dist)) + offset
    mean = float((values * dist).sum())
    return float(dist[np.abs(values - mean) >= abs(observed - mean) - 1e-9].sum())


def median_interval(values):
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(SEED)
    medians = np.median(values[rng.integers(0, len(values), (BOOTSTRAP, len(values)))], axis=1)
    return np.median(values), np.percentile(medians, 2.5), np.percentile(medians, 97.5)


def pvalue(p):  # three decimals, or two significant digits below 0.001, without an exponent
    return np.format_float_positional(float(f"{p:.2g}")) if p < 0.001 else f"{p:.3f}"


def thousands(x):
    return f"{x / 1000:.0f}"


# ---- the runs ----

def failure_kind(grade):
    """For the cells of the reference set that fail: the criteria that fail in all of them, the criteria that
    fail in some of them, their toolchains, and the values of their other factors (per factor, in the order of
    the names of the cells)."""
    every, some, toolchains, factors = None, set(), set(), []
    for cell in grade["reference_failed"]:
        criteria = set(grade["failed_cells"].get(cell) or ["build"])
        every, some = criteria if every is None else every & criteria, some | criteria
        name, toolchain = cell.split(".tc=")
        toolchains.add(toolchain)
        for i, value in enumerate(name.split(".")[1:]):
            factors += [set()] * (i + 1 - len(factors))
            factors[i] = factors[i] | {value}
    return (" ".join(sorted(every or [])), " ".join(sorted(some - (every or set()))),
            " ".join(sorted(toolchains)), " / ".join(" ".join(sorted(f)) for f in factors))


frames = []
for name in CAMPAIGN:
    d = os.path.join(ROOT, "results", "e10", name)
    part = pd.read_csv(os.path.join(d, "runs.csv"))
    extra = []
    for run_id in part["run_id"]:
        row = {"campaign": name}
        with open(os.path.join(d, "runs", run_id, "grade", "result.json")) as f:
            grade = json.load(f)
        row["reference_cells"] = grade["reference_cells"]
        row["reference_failed"] = len(grade["reference_failed"])
        (row["failed_in_all"], row["failed_in_some"], row["failed_toolchains"],
         row["failed_factors"]) = failure_kind(grade)
        with open(os.path.join(d, "runs", run_id, "diff.patch"), errors="replace") as f:
            added = "\n".join(l[1:] for l in f if l.startswith("+") and not l.startswith("+++"))
        for mechanism, pattern in MECHANISMS.items():
            row[mechanism] = bool(re.search(pattern, added))
        extra.append(row)
    frames.append(pd.concat([part, pd.DataFrame(extra)], axis=1))
runs = pd.concat(frames, ignore_index=True)
assert runs["graded"].all() and not (runs["status"] == "infra_error").any()
for column in ["portable_success", "local_success", "guidelines_used"]:
    runs[column] = runs[column].astype(bool)
runs["local_only"] = runs["local_success"] & ~runs["portable_success"]
runs["misbehaves"] = [bool(MISBEHAVIOUR & set(f"{every} {some}".split()))
                      for every, some in zip(runs["failed_in_all"], runs["failed_in_some"])]

save(runs[["campaign", "run_id", "config", "task", "condition", "rep", "status", "portable_success",
           "local_success", "reference_cells", "reference_failed", "failed_in_all", "failed_in_some",
           "failed_toolchains", "failed_factors", "misbehaves", "wall_s", "num_turns", "tokens_input", "tokens_output",
           "tokens_cache_creation", "tokens_cache_read", "tokens_total", "cost_usd", "guidelines_used"]
          + list(MECHANISMS)]
     .set_index("run_id"), "e10_runs", latex=False)


def cell(config, task, condition):
    tasks = task if isinstance(task, list) else [task]
    return runs[(runs.config == config) & runs.task.isin(tasks) & (runs.condition == condition)]


def conditions_of(config, task):
    return [c for c in CONDITIONS if not cell(config, task, c).empty]


def groups(config):
    """The rows of a configuration: its tasks and, after the last of T1-T6, these tasks together."""
    tasks = [t for t in TASKS if not runs[(runs.config == config) & (runs.task == t)].empty]
    out = []
    for t in tasks:
        out.append((t, t))
        if t == STATE_TASKS[-1]:
            out.append(("T1-T6", STATE_TASKS))
    return out


# ---- success ----

def success_test(config, task, condition, other, passed=lambda r: r.portable_success, keep=lambda r: r):
    """The test of a condition against another one over the tasks; passed(runs) marks the runs that count as
    successful, and keep(runs) selects the runs that are compared."""
    tasks = task if isinstance(task, list) else [task]
    strata = []
    for t in tasks:
        g, o = cell(config, t, condition), cell(config, t, other)
        if g.empty or o.empty:
            return ""
        g, o = keep(g), keep(o)
        strata.append((int(passed(g).sum()), len(g), int(passed(o).sum()), len(o)))
    return pvalue(stratified_exact(strata))


rows = {}
for config in CONFIGS:
    for label, task in groups(config):
        row = {}
        for what, column in [("portable", "portable_success"), ("local", "local_success"),
                             ("local only", "local_only")]:
            for c in CONDITIONS:
                r = cell(config, task, c)
                row[f"{what} {c}"] = "" if r.empty else f"{int(r[column].sum())}/{len(r)}"
        row["p guidelines vs control"] = success_test(config, task, "guidelines", "control")
        row["p guidelines vs hint"] = success_test(config, task, "guidelines", "hint")
        row["p hint vs control"] = success_test(config, task, "hint", "control")
        rows[f"{config} {label}"] = row
success = pd.DataFrame.from_dict(rows, orient="index")
success.index.name = "configuration and task"
save(success, "e10_success")

rows = []
for config in CONFIGS:
    for label, task in groups(config):
        for c in conditions_of(config, task):
            r = cell(config, task, c)
            row = {"config": config, "task": label, "condition": c, "runs": len(r)}
            for what, column in [("portable", "portable_success"), ("local", "local_success")]:
                k = int(r[column].sum())
                lo, hi = clopper_pearson(k, len(r))
                row.update({what: k, f"{what} rate": f"{k / len(r):.2f}", f"{what} from": f"{lo:.2f}",
                            f"{what} to": f"{hi:.2f}"})
            rows.append(row)
save(pd.DataFrame(rows).set_index("config"), "e10_rates", latex=False)

# ---- tokens, cost, time ----

rows = []
for config in CONFIGS:
    for label, task in groups(config):
        for c in conditions_of(config, task):
            r = cell(config, task, c)
            median, lo, hi = median_interval(r.tokens_total)
            passed = int(r.portable_success.sum())
            rows.append({
                "config": config, "task": label, "condition": c, "runs": len(r),
                "median tokens (k)": thousands(median), "from": thousands(lo), "to": thousands(hi),
                "median output tokens (k)": f"{r.tokens_output[r.status == 'completed'].median() / 1000:.1f}",
                "median turns": f"{r.num_turns.median():.0f}",
                "median time (s)": f"{r.wall_s.median():.0f}",
                "mean cost (USD)": f"{r.cost_usd.mean():.3f}" if config == "sonnet" else "",
                "tokens per completed task (k)":
                    thousands(r.tokens_total.sum() / passed) if passed else "none",
                "at time limit": int((r.status == "timeout").sum()),
                "read guidelines": int(r.guidelines_used.sum()),
            })
tokens = pd.DataFrame(rows).set_index("config")
save(tokens, "e10_tokens")

rows = []
for config in CONFIGS:
    for label, task in groups(config):
        tasks = task if isinstance(task, list) else [task]
        row = {"config": config, "task": label}
        for other in ["control", "hint"]:
            if cell(config, task, other).empty:
                row.update({f"guidelines / {other}": "", f"p vs {other}": ""})
                continue
            # the ratio for several tasks is the median of the ratios of the tasks
            ratios = [cell(config, t, "guidelines").tokens_total.median()
                      / cell(config, t, other).tokens_total.median() for t in tasks]
            p = rank_test([(cell(config, t, "guidelines").tokens_total, cell(config, t, other).tokens_total)
                           for t in tasks])
            row.update({f"guidelines / {other}": f"{np.median(ratios):.2f}", f"p vs {other}": pvalue(p)})
        rows.append(row)
save(pd.DataFrame(rows).set_index("config"), "e10_token_tests", latex=False)

# ---- failures ----

failed = runs[~runs.portable_success]
rows = []
for (config, task, condition, criteria, factors), r in failed.groupby(
        ["config", "task", "condition", "failed_in_all", "failed_factors"], sort=False):
    cells = sorted(set(r.reference_failed))
    rows.append({"config": config, "task": task, "condition": condition, "runs": len(r),
                 "at time limit": int((r.status == "timeout").sum()),
                 "local success": int(r.local_success.sum()),
                 "reference cells failed": "-".join(str(c) for c in (cells[0], cells[-1])[:len(cells)]),
                 "of": r.reference_cells.iloc[0],
                 "criteria in all these cells": criteria,
                 "in some": " ".join(sorted(set(" ".join(r.failed_in_some).split()))),
                 "toolchains": " ".join(sorted(set(" ".join(r.failed_toolchains).split()))),
                 "other factors": factors,
                 "run_ids": " ".join(sorted(r.run_id, key=lambda s: int(s.rsplit("-", 1)[1])))})
order = {c: i for i, c in enumerate(CONDITIONS)}
rows.sort(key=lambda x: (list(CONFIGS).index(x["config"]), TASKS.index(x["task"]), order[x["condition"]]))
save(pd.DataFrame(rows).set_index("config"), "e10_failures", latex=False)

# ---- design ----

rows = []
for config in CONFIGS:
    for label, task in groups(config):
        if isinstance(task, list) or task in ("T0", "T6"):  # T6: state of tasks, not of threads
            continue
        for c in conditions_of(config, task):
            r = cell(config, task, c)
            row = {"config": config, "task": label, "condition": c, "runs": len(r)}
            row.update({m: int(r[m].sum()) for m in MECHANISMS})
            rows.append(row)
save(pd.DataFrame(rows).set_index("config"), "e10_design")

# ---- sensitivity of the comparison of success ----

VARIANTS = [  # name, the runs that count as successful, the runs that are compared
    ("all criteria", lambda r: r.portable_success, lambda r: r),
    ("no misbehaviour", lambda r: ~r.misbehaves, lambda r: r),
    ("all criteria without sessions at the time limit", lambda r: r.portable_success,
     lambda r: r[r.status != "timeout"]),
]
rows = []
for config in CONFIGS:
    for label, task in groups(config):
        if label not in ("T1-T6", "R1"):
            continue
        for variant, passed, keep in VARIANTS:
            row = {"config": config, "task": label, "variant": variant}
            for c in CONDITIONS:
                r = cell(config, task, c)
                row[c] = "" if r.empty else f"{int(passed(keep(r)).sum())}/{len(keep(r))}"
            for other in ["control", "hint"]:
                row[f"p guidelines vs {other}"] = success_test(config, task, "guidelines", other, passed, keep)
            rows.append(row)
save(pd.DataFrame(rows).set_index("config"), "e10_sensitivity", latex=False)

# ---- the first pilot ----

rows = []
for config, name in PILOT.items():
    pilot = pd.read_csv(os.path.join(ROOT, "results", "e10", name, "runs.csv"))
    pilot = pilot[pilot.task.isin(STATE_TASKS)]
    for c in CONDITIONS:
        r = pilot[pilot.condition == c]
        graded = r[r.graded.astype(str) == "True"]
        rows.append({"config": config, "condition": c, "runs": len(r), "graded": len(graded),
                     "portable": int((graded.portable_success.astype(str) == "True").sum())})
save(pd.DataFrame(rows).set_index("config"), "e10_pilot", latex=False)
