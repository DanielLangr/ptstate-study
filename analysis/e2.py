#!/usr/bin/env python3
"""E2: thread-local mechanisms x thread sources.

Writes into analysis/out/:

  e2_cells.csv      one row per configuration: instances created and destroyed per thread category
                    (ranges over the native repetitions), uses of unconstructed data, persistence
  e2_summary.*      one row per mechanism, properties per toolchain (compact table)
  e2_grid.pdf/.png  class-type mechanisms x thread sources x toolchains: how many of the instances
                    created in non-main threads were destroyed

A "worker" is any thread other than the main thread. An instance counts as destroyed if its destructor
ran, at thread exit or (oneTBB enumerable_thread_specific) in the main thread at process exit.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch, Rectangle

from common import OUT, TOOLCHAINS, load, save

MECHANISMS = {
    "gnu_thread": ("__thread, trivial type", False),
    "tl_trivial": ("thread_local, trivial type", False),
    "tp_trivial": ("threadprivate, trivial type", False),
    "gnu_ptr": ("__thread pointer, new at first use", True),
    "tl_class_ns": ("thread_local, namespace scope", True),
    "tl_class_fn": ("thread_local, function-local", True),
    "tl_class_member": ("thread_local, static member", True),
    "tp_class_ns": ("threadprivate, namespace scope", True),
    "tp_class_ns_decl": ("threadprivate, namespace scope, declared first", True),
    "tp_class_fn": ("threadprivate, function-local static", True),
    "tp_class_member": ("threadprivate, static member", True),
    "pkey": ("POSIX key with destructor", True),
    "tss": ("C11 tss_t with destructor", True),
    "tbb_ets": ("tbb::enumerable_thread_specific", True),
}
SOURCES = {"omp": "OpenMP regions", "std_thread": "std::thread", "async": "std::async", "pthread": "POSIX threads",
           "tbb": "tbb::parallel_for", "par": "parallel algorithms", "detached": "detached threads"}
# Two-line column headers of the figure: the API, and how the program uses it.
SOURCES_FIGURE = {"omp": "OpenMP\nparallel regions", "std_thread": "std::thread\njoined",
                  "async": "std::async\nasync policy", "pthread": "POSIX threads\njoined",
                  "tbb": "oneTBB\nparallel_for", "par": "C++ parallel\nalgorithms",
                  "detached": "std::thread\ndetached"}
TC_SHORT = {"gcc-15": "G", "clang-22": "C", "icx-2026.2": "I"}

verdicts = load("e2", "verdicts")
runs = load("e2", "runs")
objects = load("e2", "objects")
threads = load("e2", "threads")
runs = runs[runs["mode"] == "native"]
objects = objects[(objects["mode"] == "native") & (objects.obj == "tl_data")]
threads = threads[threads["mode"] == "native"]


def span(values):
    lo, hi = int(min(values)), int(max(values))
    return str(lo) if lo == hi else f"{lo}-{hi}"


cells = []
for _, v in verdicts.iterrows():
    cell = {"mech": v.mech, "src": v.src, "tc": v.tc, "status": v.status}
    if v.status != "done":
        cells.append(cell)
        continue
    per_rep = []
    o_cfg = objects[objects.config == v.config]
    t_cfg = threads[threads.config == v.config]
    for rep, o in o_cfg.groupby("rep"):
        main = o[o.category == "main"]
        work = o[o.category != "main"]
        main_ctor, main_dtor = int(main.ctor.sum()), int(main.dtor.sum())
        t = t_cfg[t_cfg.rep == rep]
        per_rep.append({
            "created_main": main_ctor,
            "destroyed_main": min(main_ctor, main_dtor),
            "created_workers": int(work.ctor.sum()),
            "created_without_use": int(o.ctor_without_use.sum()),
            "destroyed_at_thread_exit": int(work.dtor_at_thread_exit.sum()),
            # Destructors that the main thread ran for instances of other threads.
            "destroyed_by_main": max(0, main_dtor - main_ctor),
            "destroyed_workers": int(work.dtor.sum()) + max(0, main_dtor - main_ctor),
            "uninit_uses": int(o.use_uninit.sum()),
            "created_ended": int(work[work.category == "ended"].ctor.sum()),
            "created_exit": int(work[work.category == "exit"].ctor.sum()),
            "created_alive": int(work[work.category == "alive"].ctor.sum()),
            "worker_threads_using": int(((t.category != "main") & (t.n_api > 0)).sum())
            if "bystander" not in v.src else 0,
        })
    p = pd.DataFrame(per_rep)
    for k in p.columns:
        cell[k] = span(p[k])
    r = runs[runs.config == v.config]
    cell["persisting_values"] = span(r["sum_x_persist[tl_data]"].fillna(0))
    cell["shared_addresses"] = span(r["shared_addrs"])
    lo_d, hi_d = p.destroyed_workers.min(), p.destroyed_workers.max()
    lo_c, hi_c = p.created_workers.min(), p.created_workers.max()
    if p.uninit_uses.max() > 0:
        cell["outcome"] = "unconstructed"
    elif hi_c == 0:
        cell["outcome"] = "no instances"
    elif lo_d >= hi_c:
        cell["outcome"] = "all destroyed"
    elif hi_d == 0:
        cell["outcome"] = "none destroyed"
    else:
        cell["outcome"] = "some destroyed"
    cell["fraction"] = f"{span(p.destroyed_workers)}/{span(p.created_workers)}"
    for c in ["C1", "C3", "C5", "C6", "stable", "vg_lost_study"]:
        cell[c] = v[c]
    cells.append(cell)
cells = pd.DataFrame(cells)
save(cells.set_index(["mech", "src", "tc"]), "e2_cells", latex=False)


def cell_of(mech, src, tc):
    c = cells[(cells.mech == mech) & (cells.src == src) & (cells.tc == tc)]
    return None if c.empty else c.iloc[0]


def per_tc(mech, fn):
    """A property per toolchain; one value if the toolchains agree, else G/C/I values."""
    vals = [fn(tc) for tc in TOOLCHAINS]
    if len(set(vals)) == 1:
        return vals[0]
    return ", ".join(f"{TC_SHORT[tc]}: {x}" for tc, x in zip(TOOLCHAINS, vals))


def prop(mech, src, fn):
    def one(tc):
        c = cell_of(mech, src, tc)
        if c is None:
            return "not run"
        if c.status != "done":
            return "does not compile"
        return fn(c)
    return per_tc(mech, one)


summary = {}
for mech, (label, is_class) in MECHANISMS.items():
    if cells[cells.mech == mech].empty:
        continue
    row = {}
    if is_class:
        row["constructed in a thread that does not use it"] = prop(
            mech, "omp_bystander", lambda c: "yes" if c.created_without_use != "0" else "no")
        row["used unconstructed in non-main threads"] = prop(
            mech, "std_thread", lambda c: "yes" if c.uninit_uses != "0" else "no")
        row["main thread's instance destroyed at process exit"] = prop(
            mech, "main", lambda c: "yes" if c.destroyed_main != "0" else "no")
        row["instances of joined std::threads destroyed / created"] = prop(
            mech, "std_thread", lambda c: f"{c.destroyed_workers}/{c.created_workers}")
        row["of these, destroyed at thread exit"] = prop(mech, "std_thread", lambda c: c.destroyed_at_thread_exit)
        row["instances for 6 consecutive std::threads"] = prop(mech, "std_thread", lambda c: c.created_workers)
    else:
        for k in ["constructed in a thread that does not use it", "used unconstructed in non-main threads",
                  "main thread's instance destroyed at process exit",
                  "instances of joined std::threads destroyed / created", "of these, destroyed at thread exit",
                  "instances for 6 consecutive std::threads"]:
            row[k] = "n/a"
    row["API-level threads that saw a value of an earlier one (OpenMP regions 4, 2, 4)"] = prop(
        mech, "omp", lambda c: c.persisting_values)
    row["the same for 6 consecutive std::threads"] = prop(mech, "std_thread", lambda c: c.persisting_values)
    row["address used by two threads at once"] = prop(
        mech, "omp", lambda c: "yes" if c.shared_addresses != "0" else "no")
    summary[label] = row
summary = pd.DataFrame(summary).T
summary.index.name = "mechanism"
save(summary, "e2_summary")
print(summary.T.to_string())

# ---- Figure: class-type mechanisms x (source, toolchain) ------------------------------------------
# Colours for the share of destroyed instances, in light tones: blue for all (the required outcome),
# yellow for some, orange for none; red for uses of unconstructed objects (also marked "!").
# Checked over all pairs: Delta E >= 12.8 under simulated colour-vision deficiencies, >= 15.9 with normal
# vision.
# Hatching for builds that fail (also marked with a cross). Every cell carries its outcome as text; the
# numbers of instances are in e2_cells.csv (they follow from the program and the number of CPUs).
FILL = {"none destroyed": "#f7a964", "some destroyed": "#f7eca1", "all destroyed": "#84b9f3",
        "unconstructed": "#e96767", "no instances": "#efefef"}
INK = {"none destroyed": "#0b0b0b", "some destroyed": "#0b0b0b", "all destroyed": "#0b0b0b",
       "unconstructed": "#0b0b0b", "no instances": "#0b0b0b"}
MARK = {"none destroyed": "none", "some destroyed": "some", "all destroyed": "✓", "unconstructed": "!",
        "no instances": ""}
mechs = [m for m, (_, is_class) in MECHANISMS.items() if is_class and not cells[cells.mech == m].empty]
srcs = list(SOURCES)
plt.rcParams.update({"font.size": 6.5, "font.family": "DejaVu Sans", "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(7.16, 0.21 * len(mechs) + 1.0))
gap = 0.35  # between the groups of thread sources
xs = {}
for i, s in enumerate(srcs):
    for j, tc in enumerate(TOOLCHAINS):
        xs[(s, tc)] = i * (len(TOOLCHAINS) + gap) + j
for r, mech in enumerate(mechs):
    for (s, tc), x in xs.items():
        c = cell_of(mech, s, tc)
        if c is None:
            continue
        if c.status != "done":
            ax.add_patch(Rectangle((x, r), 1, 1, facecolor="#ffffff", edgecolor="#c2c2c2", hatch="////",
                                   linewidth=0))
            ax.text(x + 0.5, r + 0.5, "×", ha="center", va="center", color="#0b0b0b", fontsize=6.5,
                    bbox={"facecolor": "#ffffff", "edgecolor": "none", "pad": 0.6})
            continue
        ax.add_patch(Rectangle((x, r), 1, 1, facecolor=FILL[c.outcome], edgecolor="#ffffff", linewidth=1.0))
        text = MARK[c.outcome]
        ax.text(x + 0.5, r + 0.5, text, ha="center", va="center", color=INK[c.outcome],
                fontsize=6.0 if len(text) == 1 else 4.8)
width = max(xs.values()) + 1
ax.set_xlim(0, width)
ax.set_ylim(len(mechs), -1.3)
ax.set_yticks([r + 0.5 for r in range(len(mechs))], [MECHANISMS[m][0] for m in mechs])
ax.set_xticks([x + 0.5 for x in xs.values()], [TC_SHORT[tc] for (_, tc) in xs])
ax.tick_params(length=0, pad=1.5)
ax.tick_params(axis="y", pad=5)  # a small space between the row labels and the grid
for i, s in enumerate(srcs):
    ax.text(i * (len(TOOLCHAINS) + gap) + len(TOOLCHAINS) / 2, -0.12, SOURCES_FIGURE[s], ha="center",
            va="bottom", fontsize=6.5, linespacing=1.15)
for side in ax.spines.values():
    side.set_visible(False)
handles = [Patch(facecolor=FILL[k], edgecolor="none", label=label) for k, label in
           [("all destroyed", "✓ all destroyed"), ("some destroyed", "some destroyed"),
            ("none destroyed", "none destroyed")]]
handles.append(Patch(facecolor=FILL["unconstructed"], edgecolor="none", label="! used unconstructed"))
handles.append(Patch(facecolor="#ffffff", edgecolor="#c2c2c2", hatch="////", linewidth=0,
                     label="× does not compile"))
fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.045), ncol=5, frameon=False,
           handlelength=1.2, columnspacing=1.6, fontsize=6.5)
fig.text(0.995, 0.005, "G = GCC 15 (libgomp), C = Clang 22 (libomp), I = icpx 2026.2 (libiomp5)",
         ha="right", va="bottom", fontsize=5.5, color="#555555")
fig.tight_layout(rect=(0, 0.1, 1, 1))
fig.savefig(f"{OUT}/e2_grid.pdf")
fig.savefig(f"{OUT}/e2_grid.png", dpi=220)
