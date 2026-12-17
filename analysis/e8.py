#!/usr/bin/env python3
"""E8: per-thread execution state.

Writes into analysis/out/:

  e8_cells.csv     one row per configuration: per kind of state, the reports of threads other than the
                   main one that see the main thread's setting (sum over the repetitions); for the
                   registration scenarios, runs in which synchronize() timed out, readers left registered,
                   and how the runs ended
  e8_inherit.*     kind of state x (thread source, settings made before or after the threads exist): do
                   the other threads see the main thread's setting
  e8_register.*    registration with a runtime: lazy with a thread_local owner versus explicit at
                   API-thread boundaries, per thread source
"""

import pandas as pd

from common import TOOLCHAINS, load, save

TC_SHORT = {"gcc-15": "G", "clang-22": "C", "icx-2026.2": "I"}
STATE = {"round": "rounding mode", "ftz": "FTZ/DAZ flags (MXCSR)", "sigmask": "signal mask",
         "locale": "locale (uselocale)", "name": "thread name", "affinity": "CPU affinity"}
SOURCES = {"omp": "OpenMP", "std_thread": "std::thread", "tbb": "oneTBB"}
WHEN = {"before": "set before the threads exist", "after": "set after"}
SIGNALS = {6: "SIGABRT", 11: "SIGSEGV"}

verdicts = load("e8", "verdicts")
runs = load("e8", "runs")
for k in ["scenario", "src", "when", "scen"]:
    verdicts[k] = verdicts[k].map(lambda x: "" if pd.isna(x) else str(x))


def total(frame, name):
    return int(frame[name].fillna(0).sum()) if name in frame.columns else 0


cells = []
for _, v in verdicts.iterrows():
    r = runs[runs.config == v.config]
    cell = {k: v[k] for k in ["config", "scenario", "src", "when", "tc", "status"]}
    cell["runs"] = len(r)
    if v.scenario == "inherit":
        for who in ["worker", "main"]:
            cell[f"reports[{who}]"] = total(r, f"n_x_reports[{who}]")
            for key in STATE:
                cell[f"{key}_seen[{who}]"] = total(r, f"sum_x_{key}_set[{who}]")
        cell["ftz_at_start"] = total(r, "sum_x_ftz_at_start")
        cell["os_threads_created"] = "-".join(sorted({str(int(x)) for x in r.os_created.dropna()}, key=int))
    else:
        signals = sorted({int(s) for s in r.signal.dropna() if s} | {int(e) - 128 for e in r.exit.dropna() if e > 128})
        cell["runs_sync_timeout"] = total(r, "sum_x_sync_timeout")
        cell["readers_registered"] = "-".join(sorted({str(int(x)) for x in r.allocs.dropna()}, key=int))
        cell["readers_left"] = "-".join(sorted({str(int(x)) for x in r.remaining.dropna()}, key=int))
        cell["runs_crashed"] = int(((r.signal.fillna(0) != 0) | (r.exit.fillna(0) != 0)).sum())
        cell["signal"] = " ".join(SIGNALS.get(s, str(s)) for s in signals)
    cells.append(cell)
cells = pd.DataFrame(cells)
save(cells.set_index("config"), "e8_cells", latex=False)


def per_toolchain(values):
    """One value if the toolchains agree, otherwise G/C/I."""
    if len(set(values.values())) == 1:
        return next(iter(values.values()))
    return "; ".join(f"{TC_SHORT[tc]}: {v}" for tc, v in values.items())


def share(seen, n):
    return "not run" if n == 0 else "yes" if seen == n else "no" if seen == 0 else f"{seen}/{n}"


inh = cells[cells.scenario == "inherit"]
rows = {}
for key, label in STATE.items():
    row = {}
    for src, slabel in SOURCES.items():
        for when, wlabel in WHEN.items():
            vals = {}
            for tc in TOOLCHAINS:
                c = inh[(inh.src == src) & (inh.when == when) & (inh.tc == tc)]
                if not c.empty:
                    vals[tc] = share(int(c.iloc[0][f"{key}_seen[worker]"]), int(c.iloc[0]["reports[worker]"]))
                    if key == "ftz" and c.iloc[0].ftz_at_start > 0:
                        vals[tc] = "on at program start"  # no evidence of inheritance
            row[f"{slabel}, {wlabel}"] = per_toolchain(vals) if vals else "not run"
    rows[label] = row
inherit = pd.DataFrame(rows).T
inherit.index.name = "threads other than the main one see the main thread's"
save(inherit, "e8_inherit")
print(inherit.to_string(), "\n")

reg = cells[cells.scenario != "inherit"]
rows = {}
for scen, label in [("register_lazy", "lazy, unregistered by a thread_local owner"),
                    ("register_explicit", "explicit at API-thread boundaries")]:
    for src, slabel in SOURCES.items():
        vals = {f: {} for f in ["sync", "left", "crash"]}
        for tc in TOOLCHAINS:
            c = reg[(reg.scenario == scen) & (reg.src == src) & (reg.tc == tc)]
            if c.empty:
                continue
            c = c.iloc[0]
            vals["sync"][tc] = f"{int(c.runs_sync_timeout)}/{int(c.runs)}"
            vals["left"][tc] = f"{c.readers_left} of {c.readers_registered}"
            vals["crash"][tc] = "none" if c.runs_crashed == 0 else f"{c.signal} in {int(c.runs_crashed)}/{int(c.runs)}"
        rows[f"{label}; {slabel}"] = {
            "runs in which synchronize() timed out": per_toolchain(vals["sync"]),
            "readers still registered at the end": per_toolchain(vals["left"]),
            "crash at process exit": per_toolchain(vals["crash"]),
        }
register = pd.DataFrame(rows).T
register.index.name = "registration; thread source"
save(register, "e8_register")
print(register.to_string())
