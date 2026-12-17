#!/usr/bin/env python3
"""E1: mapping of API-level threads to OS threads, per implementation.

Writes analysis/out/e1_openmp.{csv,tex} (OpenMP runtimes), analysis/out/e1_pause.{csv,tex} (uses of
OpenMP after a hard pause: how the process ends; all runs of both wait policies), and
analysis/out/e1_other.{csv,tex} (C++
threads, POSIX threads, oneTBB; counts are ranges over the native repetitions of all toolchains). Every cell is derived from the processed results of the newest run of
E1 (first repetition; the checker marks configurations whose counts differ between repetitions as
unstable, which the table reports).
"""

import pandas as pd

from common import OMP_RUNTIME, TOOLCHAINS, load, save

runs = load("e1", "runs")
api = load("e1", "api")
verdicts = load("e1", "verdicts")
threads = load("e1", "threads")
threads["rep"] = threads["rep"].astype(str)
runs["rep"] = runs["rep"].astype(str)
api["rep"] = api["rep"].astype(str)


def cfg(name, tc):
    return f"e1.{name}.tc={tc}"


def run_of(name, tc, rep="1"):
    r = runs[(runs.config == cfg(name, tc)) & (runs.rep == rep)]
    return r.iloc[0]


def new_threads(name, tc, region_prefix, rep="1"):
    """Number of API-level threads of the regions with the given label prefix that ran on an OS thread
    not seen before."""
    a = api[(api.config == cfg(name, tc)) & (api.rep == rep) & api.api.str.startswith(region_prefix)]
    return int((a.os_reused == 0).sum())


def unstable(name, tc):
    v = verdicts[verdicts.config == cfg(name, tc)]
    return not v.empty and int(v.iloc[0]["stable"]) == 0


def span(values):
    """A value, or the range of values over repetitions."""
    lo, hi = int(values.min()), int(values.max())
    return str(lo) if lo == hi else f"{lo}-{hi}"


def yn(b):
    return "yes" if b else "no"


rows = {}
for tc in TOOLCHAINS:
    rt = OMP_RUNTIME[tc]
    reg = "omp.regions.wait=default"
    col = {}
    col["threads reused by the next region of the same size"] = yn(new_threads(reg, tc, "omp:r2:") == 0)
    col["surplus threads terminated when a team shrinks"] = yn(new_threads(reg, tc, "omp:r4:") > 0)
    r = run_of(reg, tc)
    col["workers at process exit (regions 4,4,2,4,8): terminated during exit / left running"] = (
        f"{int(r['ended_at_exit'])}/{int(r['alive_at_exit'])}")
    nest = "omp.nested.wait=default"
    col["threads of inner teams reused by the next outer region"] = yn(new_threads(nest, tc, "omp:r2:") == 0) + (
        " (unstable)" if unstable(nest, tc) else "")
    pause = "omp.pause.wait=default"
    col["omp_pause_resource_all(soft) terminates the workers"] = yn(new_threads(pause, tc, "omp:r2:") > 0)
    col["omp_pause_resource_all(hard) terminates the workers"] = yn(new_threads(pause, tc, "omp:r3:") > 0)
    seq = "omp.std_callers_seq.wait=default"
    reused_by_next_root = new_threads(seq, tc, "omp:c1:") < 3
    col["workers of an exited root thread reused by another root thread"] = yn(reused_by_next_root)
    th = threads[(threads.config == cfg(seq, tc)) & (threads.rep == "1")]
    for_roots = th[th.api_first.fillna("").str.match(r"omp:c\d+:t[1-9]")]
    col["workers created for exited root threads: kept until process exit / created"] = (
        f"{int(for_roots.category.isin(['alive', 'exit']).sum())}/{len(for_roots)}")
    tasks = runs[(runs.config == cfg("omp.tasks_untied.wait=default", tc))]
    mig = tasks["sum_x_task_migrated[untied]"]
    col["untied tasks resumed on another OS thread (of 32)"] = (
        f"{int(mig.min())}" if mig.min() == mig.max() else f"{int(mig.min())}-{int(mig.max())}")
    rows[f"{rt} ({tc})"] = col
save(pd.DataFrame(rows), "e1_openmp")



def outcome(scenario, tc):
    """How the runs of a pause scenario end (both wait policies, all repetitions)."""
    rs = runs[runs.config.isin([cfg(f"omp.{scenario}.wait={w}", tc) for w in ("default", "passive")])]
    if rs.empty:
        raise SystemExit(f"e1: no runs of the scenario {scenario} with {tc}")
    kinds = []
    for _, r in rs.iterrows():
        if int(r["timeout"]):
            kinds.append("hangs")
        elif int(r["signal"]):
            kinds.append(f"signal {int(r['signal'])}")
        elif int(r["exit"]) or not int(r["reached_end"]):
            kinds.append(f"exit status {int(r['exit'])}")
    if not kinds:
        return "passes"
    text = "fails: " + ", ".join(sorted(set(kinds)))
    return text if len(kinds) == len(rs) else f"{text} ({len(kinds)} of {len(rs)} runs)"


def started(scenario, tc, region_prefix):
    """Number of API-level threads of a region that began, as a range over the runs of the scenario."""
    counts = []
    for w in ("default", "passive"):
        name = cfg(f"omp.{scenario}.wait={w}", tc)
        for rep in runs[runs.config == name].rep:
            a = api[(api.config == name) & (api.rep == rep) & api.api.str.startswith(region_prefix)]
            counts.append(len(a))
    return span(pd.Series(counts))


pause_rows = {}
for tc in TOOLCHAINS:
    col = {}
    col["parallel region in a function that is not inlined into the one that calls the pause"] = outcome(
        "pause", tc)
    col["parallel region with a num_threads clause, inlined into the function that calls the pause"] = outcome(
        "pause_inlined", tc)
    col["parallel region without the clause, inlined into the function that calls the pause"] = outcome(
        "pause_inlined_default", tc)
    col["inlined region with the clause: threads of the region that began (of 4)"] = started(
        "pause_inlined", tc, "omp:r2:")
    # Below, no construct is inlined into the function that calls the pause.
    col["critical constructs executed before the pause and again after it"] = outcome("pause_critical", tc)
    col["the same, with another parallel region between the pause and the second execution"] = outcome(
        "pause_critical_region", tc)
    col["critical constructs executed for the first time after the pause"] = outcome("pause_critical_first", tc)
    col["omp_get_thread_num() in the sequential part as the first use of OpenMP after the pause"] = outcome(
        "pause_thread_num", tc)
    col["omp_get_thread_num() in the sequential part after a region that follows the pause"] = outcome(
        "pause_thread_num_later", tc)
    col["other constructs and routines: omp_get_max_threads() as the first use, atomic, single, barrier, "
        "loop with schedule(dynamic) and reduction, task, taskwait, locks"] = outcome("pause_other", tc)
    pause_rows[f"{OMP_RUNTIME[tc]} ({tc})"] = col
pause_table = pd.DataFrame(pause_rows)
pause_table.index.name = "use of OpenMP after omp_pause_resource_all(omp_pause_hard)"
save(pause_table, "e1_pause")

other = {}
for name, label in [("cxx.thread", "std::thread"), ("cxx.jthread", "std::jthread"),
                    ("cxx.async", "std::async(launch::async)"), ("cxx.deferred", "std::async(launch::deferred)"),
                    ("pthread.create", "pthread_create"), ("cxx.par", "std::for_each(par)"),
                    ("tbb.parallel_for", "tbb::parallel_for"), ("tbb.arena", "tbb::task_arena(3)"),
                    ("tbb.finalize", "tbb::parallel_for + tbb::finalize")]:
    # Ranges over the native repetitions of all toolchains (oneTBB workers race with process exit).
    rs = runs[runs.config.isin([cfg(name, tc) for tc in TOOLCHAINS]) & (runs["mode"] == "native")]
    same = len({(span(g.os_created), span(g.ended_at_exit), span(g.alive_at_exit))
                for _, g in rs.groupby("tc")}) == 1
    v = (int(rs.api_threads.iloc[0]) - 1, span(rs.os_created), span(rs.ended_at_exit), span(rs.alive_at_exit))
    other[label] = {"API-level threads or tasks": v[0], "OS threads created": v[1],
                    "terminated during process exit": v[2], "left running at process exit": v[3],
                    "same for all toolchains": yn(same)}
save(pd.DataFrame(other).T, "e1_other")
print(pd.DataFrame(rows).to_string())
print()
print(pause_table.to_string())
print()
print(pd.DataFrame(other).T.to_string())
