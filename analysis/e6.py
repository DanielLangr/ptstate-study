#!/usr/bin/env python3
"""E6: nested libraries (program -> library A -> library B).

Writes into analysis/out/:

  e6_cells.csv   one row per configuration: the criteria that fail and the counts behind them (ranges over
                 the native repetitions): initializations of B's global table, B's per-thread states
                 created and released, A's cache objects, runs with a use of missing state or table
  e6_stack.*     one row per variant of A, thread source of the program, and use of B: the same per
                 toolchain (one value if the toolchains agree)

Variants of A: "single" wraps B's global functions in orphaned "omp single" constructs (as SU3lib over
WIGXJPF); "adapter" owns B's per-thread state through B's explicit-state API. The program calls A's
per-thread functions in every thread, the primary thread of an OpenMP team included.
"""

import pandas as pd

from common import TOOLCHAINS, load, save

TC_SHORT = {"gcc-15": "G", "clang-22": "C", "icx-2026.2": "I"}
VARIANTS = {"single": "orphaned omp single", "adapter": "adapter"}
SOURCES = {"omp": "OpenMP regions 4, 2, 4 after sequential use", "std_thread": "2 batches of 3 std::threads"}
USES = {"a_only": "through A only", "direct": "through A and directly"}
CRITERIA = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]

verdicts = load("e6", "verdicts")
runs = load("e6", "runs")
objects = load("e6", "objects")
native = runs[runs["mode"] == "native"]
objects = objects[objects["mode"] == "native"]


def span(values):
    values = [int(v) for v in values if pd.notna(v)]
    if not values:
        return "0"
    lo, hi = min(values), max(values)
    return str(lo) if lo == hi else f"{lo}-{hi}"


def per_rep(config, obj, column):
    o = objects[(objects.config == config) & (objects.obj == obj)]
    return o.groupby("rep")[column].sum() if len(o) else pd.Series(dtype=float)


cells = []
for _, v in verdicts.iterrows():
    r = native[native.config == v.config]
    allr = runs[runs.config == v.config]
    cell = {k: v[k] for k in ["config", "variant", "src", "b_use", "tc", "status"]}
    cell["failed"] = " ".join(c for c in CRITERIA if v[c] in ("fail", "mixed"))
    cell["sometimes"] = " ".join(c for c in CRITERIA if v[c] == "mixed")
    cell["table_inits"] = span(r.n_global_init)
    cell["table_inits_while_alive"] = span(r.repeated_global_inits)
    cell["table_frees"] = span(r.n_global_fini)
    cell["states_created"] = span(per_rep(v.config, "b_temp", "alloc"))
    cell["states_released"] = span(per_rep(v.config, "b_temp", "free"))
    cell["states_never_released"] = span(per_rep(v.config, "b_temp", "alloc").sub(
        per_rep(v.config, "b_temp", "free"), fill_value=0))
    cell["caches_created"] = span(per_rep(v.config, "a_cache", "alloc"))
    cell["runs_with_missing_state"] = f"{int((allr.n_use_uninit.fillna(0) > 0).sum())}/{len(allr)}"
    cell["stable"] = v.stable
    cells.append(cell)
cells = pd.DataFrame(cells)
save(cells.set_index("config"), "e6_cells", latex=False)


def merged(variant, src, b_use, field):
    c = cells[(cells.variant == variant) & (cells.src == src) & (cells.b_use == b_use)].set_index("tc")
    vals = [str(c.loc[tc, field]) if tc in c.index else "not run" for tc in TOOLCHAINS]
    if len(set(vals)) == 1:
        return vals[0] or "none"
    return "; ".join(f"{TC_SHORT[tc]}: {x or 'none'}" for tc, x in zip(TOOLCHAINS, vals))


rows = {}
for variant, vlabel in VARIANTS.items():
    for src, alabel in SOURCES.items():
        for b_use, ulabel in USES.items():
            rows[f"{vlabel}; {alabel}; B used {ulabel}"] = {
                "table initialized": merged(variant, src, b_use, "table_inits"),
                "of these, while one is alive": merged(variant, src, b_use, "table_inits_while_alive"),
                "states of B created": merged(variant, src, b_use, "states_created"),
                "never released": merged(variant, src, b_use, "states_never_released"),
                "runs with a use of missing state or table": merged(variant, src, b_use, "runs_with_missing_state"),
                "criteria failed": merged(variant, src, b_use, "failed"),
            }
stack = pd.DataFrame(rows).T
stack.index.name = "A built on B with; program; B used"
save(stack, "e6_stack")
print(stack.to_string())
