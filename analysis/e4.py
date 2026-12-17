#!/usr/bin/env python3
"""E4: mixed runtimes in one process.

Writes into analysis/out/:

  e4_cells.csv    one row per configuration: how the runs ended, the runtimes mapped into the process, the
                  runtime the library's OpenMP calls were bound to, thread counts (ranges over the native
                  repetitions), nesting level and team size seen by the library, the library's per-thread
                  objects created and destroyed
  e4_openmp.*     OpenMP library x OpenMP program (linked at build time), per toolchain pair
  e4_threads.*    OS threads created per library API x thread source of the program
  e4_plugins.*    a program without OpenMP that loads two OpenMP libraries with dlopen
"""

import pandas as pd

from common import OMP_RUNTIME, TOOLCHAINS, load, save

TC_NAME = {"gcc-15": "GCC", "clang-22": "Clang", "icx-2026.2": "icpx"}
RUNTIMES = ["libgomp.so", "libomp.so", "libiomp5.so"]
SOURCES = {"seq": "main thread only", "omp": "OpenMP region of 4", "std_thread": "3 std::threads",
           "tbb": "tbb::parallel_for"}
SIGNALS = {6: "SIGABRT", 11: "SIGSEGV"}
FACTORS = ["case", "lib_api", "lib_tc", "prog_tc", "src", "dup", "a", "b", "scope"]

verdicts = load("e4", "verdicts")
for k in FACTORS:
    verdicts[k] = verdicts[k].map(lambda x: "" if pd.isna(x) else str(x)) if k in verdicts.columns else ""
verdicts.loc[verdicts.case == "", "case"] = "linked"
runs = load("e4", "runs")
runs = runs[runs["mode"] == "native"]
objects = load("e4", "objects")
objects = objects[(objects["mode"] == "native") & (objects.obj == "lib_tl")]


def span(values):
    values = [v for v in values if pd.notna(v)]
    if not values:
        return ""
    lo, hi = int(min(values)), int(max(values))
    return str(lo) if lo == hi else f"{lo}-{hi}"


def column(frame, name):
    return frame[name] if name in frame.columns else pd.Series(dtype=float)


def texts(frame, name):
    """Distinct values of a text column over the runs of a configuration."""
    vals = set()
    for v in column(frame, name).dropna():
        vals.update(str(v).split(" | "))
    return "/".join(sorted(vals))


def mean(frame, name):
    n = column(frame, "n_" + name).fillna(0).sum()
    return "" if n == 0 else f"{column(frame, 'sum_' + name).fillna(0).sum() / n:g}"


cells = []
for _, v in verdicts.iterrows():
    cell = {k: v[k] for k in ["config", *FACTORS, "status"]}
    if v.status != "done":
        cell["outcome"] = "does not build"
        cells.append(cell)
        continue
    r = runs[runs.config == v.config]
    o = objects[objects.config == v.config]
    signals = sorted({int(s) for s in r.signal.dropna() if s})
    exits = sorted({int(e) for e in r.exit.dropna() if e})
    failed = int(((r.signal.fillna(0) != 0) | (r.exit.fillna(0) != 0)).sum())
    if failed:
        cell["outcome"] = "abort" if signals == [6] else "crash (" + " ".join(
            SIGNALS.get(s, str(s)) for s in signals) + f"{' exit ' + span(exits) if exits else ''})"
        if failed != len(r):
            cell["outcome"] += f" in {failed}/{len(r)} runs"
    else:
        cell["outcome"] = "ok"
    cell["runtimes_mapped"] = " ".join(n.removesuffix(".so") for n in RUNTIMES
                                       if column(r, f"sum_x_rt[{n}]").fillna(0).max() > 0)
    cell["tbb_from"] = texts(r, "text_x_rt_path[libtbb.so]")
    for tc in TOOLCHAINS:
        cell[f"runtime_bound[{tc}]"] = texts(r, f"text_x_lib_rt[{tc}]")
    cell["os_threads_created"] = span(r.os_created)
    cell["alive_at_exit"] = span(r.alive_at_exit)
    cell["ended_at_exit"] = span(r.ended_at_exit)
    cell["lib_level_outside"] = mean(r, "x_lib_level_outside")
    cell["lib_team"] = mean(r, "x_lib_team")
    per_rep = o.groupby("rep")[["ctor", "dtor"]].sum()
    cell["lib_objects_created"] = span(per_rep.ctor) if len(per_rep) else "0"
    cell["lib_objects_destroyed"] = span(per_rep.dtor) if len(per_rep) else "0"
    for c in ["C3", "C4", "C5", "C6", "stable", "vg_error_kinds"]:
        cell[c] = v[c]
    cells.append(cell)
cells = pd.DataFrame(cells)
save(cells.set_index("config"), "e4_cells", latex=False)


def pick(**keys):
    c = cells
    for k, val in keys.items():
        c = c[c[k] == str(val)]
    return None if c.empty else c.iloc[0]


def get(field, **keys):
    c = pick(**keys)
    if c is None:
        return "not run"
    if c.status != "done" or field == "outcome":
        return c.outcome
    return c[field] if c.outcome == "ok" else c.outcome


def short_rt(name):
    return name.split(".so")[0] if name else "?"


# ---- OpenMP library in an OpenMP program -------------------------------------------------------------
rows = {}
for lib_tc in TOOLCHAINS:
    for prog_tc in TOOLCHAINS:
        k = {"case": "linked", "lib_api": "omp", "lib_tc": lib_tc, "prog_tc": prog_tc, "dup": "default"}
        c = pick(src="omp", **k)
        if c is None:
            continue
        bound = short_rt(c[f"runtime_bound[{lib_tc}]"])
        row = {
            "runtimes mapped": c.runtimes_mapped,
            "library's OpenMP calls bound to": bound,
            "library region inside a program region": {"1": "nested (level 2)", "0": "not seen as nested"}.get(
                c.lib_level_outside, c.lib_level_outside),
            "its team size (3 requested)": c.lib_team,
            "OS threads created (program region of 4)": c.os_threads_created,
        }
        if lib_tc != prog_tc:
            same = all(get("os_threads_created", src=s, **{**k, "dup": "TRUE"}) == get("os_threads_created", src=s, **k)
                       and get("outcome", src=s, **{**k, "dup": "TRUE"}) == get("outcome", src=s, **k) for s in SOURCES)
            row["KMP_DUPLICATE_LIB_OK=TRUE"] = "no difference" if same else "differs"
        else:
            row["KMP_DUPLICATE_LIB_OK=TRUE"] = "n/a"
        rows[f"{TC_NAME[lib_tc]} ({OMP_RUNTIME[lib_tc]}) in {TC_NAME[prog_tc]} ({OMP_RUNTIME[prog_tc]})"] = row
openmp = pd.DataFrame(rows).T
openmp.index.name = "library in program (toolchain and its runtime)"
save(openmp, "e4_openmp")
print(openmp.to_string(), "\n")

# ---- OS threads per library API and thread source ----------------------------------------------------
rows = {}
for lib_api, alabel in [("omp", "OpenMP region of 3"), ("tbb", "tbb::parallel_for")]:
    for src, slabel in SOURCES.items():
        row = {}
        for field, flabel in [("os_threads_created", "OS threads created"),
                              ("lib_objects_created", "library's per-thread objects created"),
                              ("lib_objects_destroyed", "destroyed")]:
            def one(tc, field=field):
                return get(field, case="linked", lib_api=lib_api, lib_tc=tc, prog_tc=tc, src=src, dup="default")
            vals = [one(tc) for tc in TOOLCHAINS]
            row[flabel] = vals[0] if len(set(vals)) == 1 else "; ".join(
                f"{TC_NAME[tc]}: {x}" for tc, x in zip(TOOLCHAINS, vals))
        rows[f"{alabel}; {slabel}"] = row
threads = pd.DataFrame(rows).T
threads.index.name = "library uses; program calls it from (same toolchain)"
save(threads, "e4_threads")
print(threads.to_string(), "\n")

# ---- Plugins -----------------------------------------------------------------------------------------
rows = {}
plug = cells[cells.case == "plugins"]
for a in TOOLCHAINS:
    for b in TOOLCHAINS:
        for scope in ["local", "global"]:
            c = pick(case="plugins", a=a, b=b, scope=scope, dup="default")
            if c is None:
                continue
            d = pick(case="plugins", a=a, b=b, scope=scope, dup="TRUE")
            row = {"outcome": c.outcome}
            ok = c if c.outcome == "ok" else d
            row["with KMP_DUPLICATE_LIB_OK=TRUE"] = "not run" if d is None else d.outcome
            if ok is not None and ok.outcome == "ok":
                row["first library bound to"] = short_rt(ok[f"runtime_bound[{a}]"])
                row["second library bound to"] = short_rt(ok[f"runtime_bound[{b}]"])
                row["OS threads created"] = ok.os_threads_created
            rows[f"{TC_NAME[a]}, then {TC_NAME[b]}; RTLD_{scope.upper()}"] = row
if rows:
    plugins = pd.DataFrame(rows).T.fillna("")
    plugins.index.name = "libraries loaded (in this order); dlopen scope"
    save(plugins, "e4_plugins")
    print(plugins.to_string())
