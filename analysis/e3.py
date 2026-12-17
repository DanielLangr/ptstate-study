#!/usr/bin/env python3
"""E3: library forms, linking, TLS models, dlopen/dlclose.

Writes into analysis/out/:

  e3_cells.csv    one row per configuration: how the runs ended, instances created and destroyed in the
                  main thread and in the other threads (ranges over the native repetitions), uses of
                  unconstructed data, results of dlopen/dlclose, memory errors found by valgrind
  e3_forms.*      library form x mechanism: the outcome per toolchain, or "as header-only" if it does
                  not differ from the header-only form
  e3_dlclose.*    dlclose while threads hold per-thread data of the library
  e3_dup.*        a static library linked into both a shared library and the executable
  e3_big_tls.*    dlopen of a library with a large initial-exec TLS block
  e3_odr.*        header-only library that chooses threadprivate or thread_local by _OPENMP, used by
                  one translation unit compiled with OpenMP and one without

An outcome is written as "D/C" (instances destroyed / created in the threads other than the main one),
with "!" appended if an unconstructed object was used; or as the way the build or the runs failed.
"""

import pandas as pd

from common import TOOLCHAINS, load, save

MECHANISMS = {"tl_class_ns": "thread_local, namespace scope", "gnu_ptr": "__thread pointer, new at first use",
              "pkey": "POSIX key with destructor", "tp_class_member": "threadprivate, static member"}
FORMS = {"header": "header-only", "static": "static library", "shared": "shared library",
         "shared_ie": "shared library, initial-exec TLS", "shared_gnu2": "shared library, TLS descriptors",
         "dlopen_early": "dlopen before the threads exist", "dlopen_late": "dlopen after the threads exist",
         "dlopen_late_ie": "dlopen after the threads exist, initial-exec TLS",
         "dlclose": "dlclose while the threads are alive",
         "dlclose_nounique": "the same, library built with -fno-gnu-unique (GCC only)"}
SOURCES = {"omp": "OpenMP", "std_thread": "std::thread"}
TC_SHORT = {"gcc-15": "G", "clang-22": "C", "icx-2026.2": "I"}
SIGNALS = {4: "SIGILL", 6: "SIGABRT", 7: "SIGBUS", 8: "SIGFPE", 11: "SIGSEGV"}

FACTORS = ["case", "tc", "mech", "form", "src", "vis", "size", "when", "surplus", "type", "opt", "order"]

verdicts = load("e3", "verdicts")
for k in FACTORS:  # factors as strings ("" where a factor does not apply)
    verdicts[k] = verdicts[k].map(lambda x: "" if pd.isna(x) else str(x).removesuffix(".0")) \
        if k in verdicts.columns else ""
runs_all = load("e3", "runs")
runs = runs_all[runs_all["mode"] == "native"]
objects = load("e3", "objects")
objects = objects[objects["mode"] == "native"]
threads = load("e3", "threads")
threads = threads[threads["mode"] == "native"]


def span(values):
    values = [v for v in values if pd.notna(v)]
    if not values:
        return ""
    lo, hi = int(min(values)), int(max(values))
    return str(lo) if lo == hi else f"{lo}-{hi}"


def column(frame, name):
    return frame[name] if name in frame.columns else pd.Series(dtype=float)


def per_tc(fn):
    """A value per toolchain; one value if the toolchains agree, else "G: ...; C: ...; I: ...". """
    vals = [fn(tc) for tc in TOOLCHAINS]
    if len(set(vals)) == 1:
        return vals[0]
    return "; ".join(f"{TC_SHORT[tc]}: {x}" for tc, x in zip(TOOLCHAINS, vals))


cells = []
for _, v in verdicts.iterrows():
    cell = {k: v[k] for k in ["config", *FACTORS, "status"]}
    if v.status != "done":
        cell["outcome"] = "does not build"
        cells.append(cell)
        continue
    r = runs[runs.config == v.config]
    o = objects[(objects.config == v.config) & (objects.obj == "tl_data")]
    t = threads[threads.config == v.config]
    per_rep = []
    for rep in sorted(r.rep.unique()):
        orep = o[o.rep == rep]
        main, work = orep[orep.category == "main"], orep[orep.category != "main"]
        trep = t[t.rep == rep]
        per_rep.append({
            "created_main": int(main.ctor.sum()),
            "destroyed_main": int(main.dtor.sum()),
            "created_workers": int(work.ctor.sum()),
            "destroyed_workers": int(work.dtor.sum()),
            "uninit_uses": int(orep.use_uninit.sum()),
            "worker_threads_using": int(((trep.category != "main") & (trep.n_api > 0)).sum()),
        })
    p = pd.DataFrame(per_rep)
    for k in p.columns:
        cell[k] = span(p[k])
    signals = sorted({int(s) for s in r.signal.dropna() if s})
    exits = sorted({int(e) for e in r.exit.dropna() if e})
    cell["signals"] = " ".join(SIGNALS.get(s, str(s)) for s in signals)
    cell["crashed_runs"] = f"{int(((r.signal.fillna(0) != 0) | (r.exit.fillna(0) != 0)).sum())}/{len(r)}"
    cell["dlopen_ok"] = span(column(r, "sum_x_dlopen_ok"))
    cell["dlclose_ok"] = span(column(r, "sum_x_dlclose"))
    cell["still_mapped"] = span(column(r, "sum_x_still_mapped"))
    for variant in ["threadprivate", "thread_local"]:
        cell[f"calls_{variant}"] = span(column(r, f"n_x_odr_variant[{variant}]").fillna(0))
    for c in ["C1", "C3", "C5", "C6", "stable", "vg_error_kinds"]:
        cell[c] = v[c]
    if signals or exits:
        cell["outcome"] = "crash (" + (cell["signals"] or f"exit {span(exits)}") + ")"
        if cell["crashed_runs"].split("/")[0] != cell["crashed_runs"].split("/")[1]:
            cell["outcome"] += f" in {cell['crashed_runs']} runs"
    elif cell["dlopen_ok"] == "0":
        cell["outcome"] = "dlopen fails"
    else:
        cell["outcome"] = f"{cell['destroyed_workers']}/{cell['created_workers']}"
        if p.uninit_uses.max() > 0:
            cell["outcome"] += "!"
    cells.append(cell)
cells = pd.DataFrame(cells)
save(cells.set_index("config"), "e3_cells", latex=False)


def pick(**keys):
    c = cells
    for k, val in keys.items():
        c = c[c[k] == str(val)]
    return None if c.empty else c.iloc[0]


def outcome(**keys):
    c = pick(**keys)
    return "not run" if c is None else c.outcome


# ---- Forms ------------------------------------------------------------------------------------------
def form_cell(mech, form):
    def one(tc):
        return ", ".join(outcome(case="forms", mech=mech, form=form, src=s, tc=tc) for s in SOURCES)
    return {tc: one(tc) for tc in TOOLCHAINS if pick(case="forms", mech=mech, form=form, tc=tc) is not None}


forms = {}
for form, flabel in FORMS.items():
    row = {}
    for mech, mlabel in MECHANISMS.items():
        here, ref = form_cell(mech, form), form_cell(mech, "header")
        if not here:
            row[mlabel] = "not run"
        elif form != "header" and here == ref:
            row[mlabel] = "as header-only"
        elif len(here) == len(TOOLCHAINS) and len(set(here.values())) == 1:
            row[mlabel] = here[TOOLCHAINS[0]]
        else:
            row[mlabel] = "; ".join(f"{TC_SHORT[tc]}: {x}" for tc, x in here.items())
    forms[flabel] = row
forms = pd.DataFrame(forms).T
forms.index.name = "library form (outcomes: OpenMP regions, std::threads)"
save(forms, "e3_forms")
print(forms.to_string(), "\n")

# ---- dlclose ----------------------------------------------------------------------------------------
rows = {}
for mech, mlabel in MECHANISMS.items():
    for tc, form in [(tc, form) for tc in TOOLCHAINS for form in ["dlclose", "dlclose_nounique"]]:
        if pick(case="forms", mech=mech, form=form, tc=tc) is None:
            continue
        row = {}
        for src, slabel in SOURCES.items():
            c = pick(case="forms", mech=mech, form=form, src=src, tc=tc)
            if c is None or c.status != "done":
                row[f"{slabel}: outcome"] = "not run" if c is None else c.outcome
                continue
            row[f"{slabel}: library still mapped after dlclose"] = {"1": "yes", "0": "no"}.get(c.still_mapped,
                                                                                         c.still_mapped)
            row[f"{slabel}: outcome"] = c.outcome
            row[f"{slabel}: valgrind errors"] = c.vg_error_kinds if pd.notna(c.vg_error_kinds) else ""
        rows[(mlabel, tc + (", -fno-gnu-unique" if form != "dlclose" else ""))] = row
dlclose = pd.DataFrame(rows).T
dlclose.index.names = ["mechanism", "toolchain"]
save(dlclose, "e3_dlclose", latex=False)
flat = dlclose.copy()
flat.index = [f"{m}, {tc}" for m, tc in flat.index]
flat.index.name = "mechanism, toolchain"
save(flat.fillna(""), "e3_dlclose")
print(dlclose.to_string(), "\n")

# ---- Duplicated state -------------------------------------------------------------------------------
rows = {}
for mech in ["tl_class_ns", "gnu_ptr", "pkey"]:
    for vis, vlabel in [("default", "default (symbols interposed)"), ("hidden", "--exclude-libs,ALL")]:
        row = {}
        for src, slabel in SOURCES.items():
            def one(tc, src=src):
                c = pick(case="dup", mech=mech, vis=vis, src=src, tc=tc)
                if c is None or c.status != "done":
                    return "not run" if c is None else c.outcome
                return f"main {c.created_main}, others {c.created_workers} in {c.worker_threads_using} threads"
            row[f"{slabel}: instances created"] = per_tc(one)
        rows[f"{MECHANISMS[mech]}; {vlabel}"] = row
dup = pd.DataFrame(rows).T
dup.index.name = "mechanism; symbols of the copy in the shared library"
save(dup, "e3_dup")
print(dup.to_string(), "\n")

# ---- Large initial-exec TLS -------------------------------------------------------------------------
def big_outcome(c):
    if c.status != "done" or c.outcome.startswith("crash"):
        return c.outcome
    return {"1": "loaded", "0": "dlopen fails"}.get(c.dlopen_ok, c.dlopen_ok)


big_cells = cells[cells.case == "big_tls"]
rows = {}
for size in sorted(big_cells["size"].unique(), key=int):
    row = {}
    variants = big_cells[["when", "surplus"]].drop_duplicates().itertuples(index=False)
    for when, surplus in sorted(variants, key=lambda x: (int(x[1] or 0), x[0])):
        def one(tc):
            got = [big_outcome(c) for _, c in big_cells[(big_cells["size"] == size) & (big_cells.when == when)
                                                        & (big_cells.surplus == surplus)
                                                        & (big_cells.tc == tc)].iterrows()]
            return ", ".join(sorted(set(got))) if got else "not run"
        label = "dlopen " + {"early": "before the threads exist", "late": "after the threads exist",
                             "": "after the threads exist"}[when]
        label += f", optional static TLS {int(surplus)} bytes" if surplus else ""
        row[label] = per_tc(one)
    rows[f"{size} bytes"] = row
big = pd.DataFrame(rows).T
big.index.name = "size of the initial-exec TLS block"
save(big, "e3_big_tls")
print(big.to_string(), "\n")

# ---- ODR --------------------------------------------------------------------------------------------
odr = cells[cells.case == "odr"]
rows = {}
keys = odr[["form"]].drop_duplicates()["form"].tolist()
for form in keys:
    row = {}
    for tc in TOOLCHAINS:
        c = pick(case="odr", form=form, tc=tc)
        if c is None:
            row[tc] = "not run"
        elif c.status != "done":
            row[tc] = c.outcome
        elif c.outcome.startswith("crash"):
            row[tc] = c.outcome
        else:
            row[tc] = (f"threadprivate {c.calls_threadprivate}, thread_local {c.calls_thread_local} calls; "
                       f"instances: main {c.created_main}, others {c.created_workers}")
    rows[form.removeprefix("odr_").replace("_first", " first").replace("_", ", ", 2)] = row
odr_table = pd.DataFrame(rows).T
odr_table.index.name = "variant (type, optimization, link order)"
save(odr_table, "e3_odr")
print(odr_table.to_string())
