#!/usr/bin/env python3
"""E7: task-level and API-thread-level semantics of per-thread state.

Writes into analysis/out/:

  e7_cells.csv    one row per configuration: runs with corrupted results or stale state, and the counts
                  (ranges over the repetitions)
  e7_cache.*      a reference into a thread-local cache held across a task scheduling point: corrupted
                  results of 64 tasks, per toolchain
  e7_partial.*    per-thread partial results without and with a reset at the start of every API-level
                  thread: API-level threads that found a value of a previous one, per toolchain
"""

import pandas as pd

from common import TOOLCHAINS, load, save

TC_NAME = {"gcc-15": "GCC", "clang-22": "Clang", "icx-2026.2": "icpx"}
CACHE = {
    "cache_taskwait_tied": "OpenMP tied tasks, taskwait on child tasks",
    "cache_taskwait_untied": "OpenMP untied tasks, taskwait on child tasks",
    "cache_taskyield_untied": "OpenMP untied tasks, taskyield",
    "cache_tbb": "oneTBB task_group, wait on an inner task_group",
    "cache_copy_untied": "OpenMP untied tasks, taskwait; value copied before it",
}
PARTIAL = {
    "partial_omp": ("OpenMP regions of 4, 2, 4 threads", "no"), "partial_omp_reset": ("OpenMP regions of 4, 2, 4 threads", "yes"),
    "partial_tbb": ("3 calls of tbb::parallel_for, 32 tasks each", "no"),
    "partial_tbb_reset": ("3 calls of tbb::parallel_for, 32 tasks each", "yes"),
    "partial_std": ("2 batches of 3 std::threads", "no"), "partial_std_reset": ("2 batches of 3 std::threads", "yes"),
}

verdicts = load("e7", "verdicts")
runs = load("e7", "runs")


def span(values):
    values = [int(v) for v in values if pd.notna(v)]
    if not values:
        return ""
    lo, hi = min(values), max(values)
    return str(lo) if lo == hi else f"{lo}-{hi}"


cells = []
for _, v in verdicts.iterrows():
    r = runs[runs.config == v.config]
    cells.append({
        "config": v.config, "scen": v.scen, "tc": v.tc, "status": v.status, "runs": len(r),
        "runs_corrupted": int((r.n_check_fail.fillna(0) > 0).sum()),
        "corrupted_results": span(r["sum_x_corrupted[cache]"]),
        "runs_stale": int((r.n_stale.fillna(0) > 0).sum()),
        "stale_api_threads": span(r.n_stale),
        "api_threads": span(r.api_threads - 2),  # without the two entries of the main thread (start, end)
        "os_threads": span(r.os_threads),
        "C4": v.C4, "C8": v.C8, "stable": v.stable,
    })
cells = pd.DataFrame(cells)
save(cells.set_index("config"), "e7_cells", latex=False)


def cell(scen, tc):
    c = cells[(cells.scen == scen) & (cells.tc == tc)]
    return None if c.empty else c.iloc[0]


rows = {}
for scen, label in CACHE.items():
    row = {}
    for tc in TOOLCHAINS:
        c = cell(scen, tc)
        row[TC_NAME[tc]] = "not run" if c is None else (
            "0" if c.runs_corrupted == 0 else f"{c.corrupted_results} (in {c.runs_corrupted}/{c.runs} runs)")
    rows[label] = row
cache = pd.DataFrame(rows).T
cache.index.name = "reference held across (corrupted results of 64 tasks)"
save(cache, "e7_cache")
print(cache.to_string(), "\n")

rows = {}
for scen, (label, reset) in PARTIAL.items():
    row = {}
    for tc in TOOLCHAINS:
        c = cell(scen, tc)
        row[TC_NAME[tc]] = "not run" if c is None else f"{c.stale_api_threads} of {c.api_threads}"
    rows[f"{label}; reset: {reset}"] = row
partial = pd.DataFrame(rows).T
partial.index.name = "API-level threads that found a value of a previous one"
save(partial, "e7_partial")
print(partial.to_string())
