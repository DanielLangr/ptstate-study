#!/usr/bin/env python3
"""E9: cost of accessing per-thread state.

Writes into analysis/out/:

  e9_cells.csv      one row per toolchain, accessor, context, thread count, and kind of measurement
                    (access, kernel): nanoseconds per call as the median over the processes of the medians
                    of their repetitions, a bootstrap 95% confidence interval of this median, the minimum
                    over all repetitions and the maximum over the medians of the processes, the number of
                    processes (n) and how many of them are more than 5% off the median (off), whether
                    the scratch buffer was placed as in the baseline in all of them (aligned; empty for
                    the first runs, which did not record it), and the ratio and the difference (ns) to
                    the explicit-pointer accessor ("arg") of the same toolchain, context, and thread
                    count; a run with one process per configuration (the first runs) is summarized over
                    its repetitions instead
  e9_access.*       accessor x context: median nanoseconds per access with one thread, per toolchain
  e9_kernel.*       accessor x context: overhead of a small kernel that uses a per-thread scratch buffer,
                    relative to passing the buffer as an argument (percent, one thread), per toolchain
  e9_access.pdf/.png  the medians and confidence intervals of e9_access, one panel per toolchain
  e9_threads.*      per toolchain, the range over the accessors and contexts of the time per access and
                    per kernel call with 8 threads relative to 1 thread (the global variable, which the
                    threads share, is left out)
  e9_layout.*       per toolchain and kind of measurement (one thread): how many processes were slower
                    than the median of their configuration by more than 5% and by more than 20%, and the
                    largest such ratio; this is the effect of the memory layout, which the benchmark
                    randomizes in every process (bench/README.md)

Results from a machine that was not in its benchmark mode are preliminary (see the meta.yaml of the run).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

from common import OMP_RUNTIME, OUT, TOOLCHAINS, load, save

TC_NAME = {"gcc-15": "GCC 15", "clang-22": "Clang 22", "icx-2026.2": "icpx 2026.2"}
ACCESSORS = {
    "arg": "explicit pointer (argument)",
    "global": "global variable (not per-thread)",
    "gnu_thread": "__thread",
    "tl_trivial": "thread_local, trivial type",
    "tl_dyn": "thread_local, dynamic initialization",
    "tl_fn": "thread_local, function-local",
    "tl_ptr": "thread_local pointer, lazy allocation",
    "owned": "library-owned state (generation check)",
    "tp": "threadprivate, trivial type",
    "tp_class": "threadprivate, class type",
    "pkey": "pthread_getspecific",
    "ets": "tbb::enumerable_thread_specific",
}
CONTEXTS = {
    "exe": "in the executable",
    "shared": "shared library",
    "shared_ie": "shared library, initial-exec TLS",
    "shared_gnu2": "shared library, TLS descriptors",
    "dlopen": "library loaded with dlopen",
}

m = load("e9", "measurements")
m["ns"] = m.ns_per_call.astype(float)
m["threads"] = m.threads.astype(int)
for k in ["tc", "acc", "ctx", "kind"]:
    m[k] = m[k].astype(str)
verdicts = load("e9", "verdicts")

rng = np.random.default_rng(20261205)


def summary(g):
    """Summary of the measurements of one cell: over the medians of its processes, or, if there is only
    one process, over its repetitions."""
    per_process = g.groupby("rep").ns.median()
    values = np.asarray(per_process if len(per_process) > 1 else g.ns, dtype=float)
    median = np.median(values)
    boot = np.median(rng.choice(values, size=(2000, len(values)), replace=True), axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    aligned = "" if "aligned" not in g or g.aligned.isna().all() else ("yes" if (g.aligned == 1).all() else "no")
    return {"n": len(per_process), "off": int((np.abs(per_process / median - 1) > 0.05).sum()),
            "aligned": aligned, "median": median, "ci_lo": lo, "ci_hi": hi, "min": g.ns.min(),
            "max": per_process.max()}


cells = []
for (tc, acc, ctx, threads, kind), g in m.groupby(["tc", "acc", "ctx", "threads", "kind"], sort=False):
    cells.append({"tc": tc, "acc": acc, "ctx": ctx, "threads": threads, "kind": kind, **summary(g)})
cells = pd.DataFrame(cells)
base = cells[cells.acc == "arg"].set_index(["tc", "ctx", "threads", "kind"])["median"]
cells["ratio_to_arg"] = [row["median"] / base.get((row.tc, row.ctx, row.threads, row.kind), np.nan)
                         for _, row in cells.iterrows()]
cells["diff_to_arg"] = [row["median"] - base.get((row.tc, row.ctx, row.threads, row.kind), np.nan)
                        for _, row in cells.iterrows()]
order = {k: i for i, k in enumerate(ACCESSORS)}
cells = cells.sort_values(["kind", "threads", "tc", "ctx", "acc"],
                          key=lambda c: c.map(order) if c.name == "acc" else c).reset_index(drop=True)
out = cells.copy()
for c in ["median", "ci_lo", "ci_hi", "min", "max", "ratio_to_arg", "diff_to_arg"]:
    out[c] = out[c].map(lambda x: "" if pd.isna(x) else f"{x:.3f}")
save(out.set_index(["tc", "acc", "ctx", "threads", "kind"]), "e9_cells", latex=False)

failed = verdicts[verdicts.status != "done"]


def cell(tc, acc, ctx, kind, threads=1):
    c = cells[(cells.tc == tc) & (cells.acc == acc) & (cells.ctx == ctx) & (cells.kind == kind)
              & (cells.threads == threads)]
    return None if c.empty else c.iloc[0]


def table(kind, fmt, name, index_name):
    rows = {}
    for acc, label in ACCESSORS.items():
        row = {}
        for ctx, clabel in CONTEXTS.items():
            vals = []
            for tc in TOOLCHAINS:
                c = cell(tc, acc, ctx, kind)
                vals.append("–" if c is None else fmt(c))
            row[clabel] = " / ".join(vals)
        rows[label] = row
    t = pd.DataFrame(rows).T
    t.index.name = index_name
    save(t, name)
    print(t.to_string(), "\n")


table("access", lambda c: f"{c['median']:.2f}", "e9_access", "accessor (ns per access: GCC / Clang / icpx)")
table("kernel", lambda c: "–" if pd.isna(c.ratio_to_arg) else f"{100 * (c.ratio_to_arg - 1):+.0f}", "e9_kernel",
      "accessor (kernel time relative to an explicit pointer, %: GCC / Clang / icpx)")

# ---- 8 threads relative to 1 thread -------------------------------------------------------------------
one = cells[cells.threads == 1].set_index(["tc", "acc", "ctx", "kind"])["median"]
many = cells[(cells.threads == 8) & (cells.acc != "global")].copy()
many["rel"] = [100 * (r["median"] / one.get((r.tc, r.acc, r.ctx, r.kind), np.nan) - 1) for _, r in many.iterrows()]
rows = {}
for tc in TOOLCHAINS:
    row = {}
    for kind, label in [("access", "time per access"), ("kernel", "time per kernel call")]:
        rel = many[(many.tc == tc) & (many.kind == kind)].rel.dropna()
        row[f"{label}, 8 threads relative to 1 (%)"] = "–" if rel.empty else f"{rel.min():+.1f} to {rel.max():+.1f}"
        row[f"{label}: cells more than 5% apart"] = "–" if rel.empty else f"{int((rel.abs() > 5).sum())}/{len(rel)}"
    rows[TC_NAME[tc]] = row
t = pd.DataFrame(rows).T
t.index.name = "toolchain"
save(t, "e9_threads")
print(t.to_string(), "\n")

# ---- Effect of the memory layout: processes slower than the median of their configuration ----------
per_process = m[m.threads == 1].groupby(["tc", "acc", "ctx", "kind", "rep"]).ns.median().reset_index()
per_process["rel"] = per_process.ns / per_process.groupby(["tc", "acc", "ctx", "kind"]).ns.transform("median")
rows = {}
for tc in TOOLCHAINS:
    for kind, label in [("access", "access"), ("kernel", "kernel")]:
        rel = per_process[(per_process.tc == tc) & (per_process.kind == kind)].rel
        if rel.empty:
            continue
        rows[f"{TC_NAME[tc]}, {label}"] = {
            "processes": len(rel),
            "more than 5% slower (%)": f"{100 * (rel > 1.05).mean():.1f}",
            "more than 20% slower (%)": f"{100 * (rel > 1.20).mean():.1f}",
            "slowest, relative to the median": f"{rel.max():.2f}",
        }
t = pd.DataFrame(rows).T
t.index.name = "toolchain, measurement (one thread)"
save(t, "e9_layout")
print(t.to_string(), "\n")

# ---- Figure ------------------------------------------------------------------------------------------
# Categorical palette (fixed order, validated for colour-vision deficiencies); the contexts also differ by
# marker shape, and the values are in e9_access.csv.
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
MARKERS = ["o", "s", "D", "^", "v"]
INK, MUTED, GRID = "#0b0b0b", "#555555", "#e4e4e4"
plt.rcParams.update({"font.size": 6.5, "font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK})
accessors = [a for a in ACCESSORS if not cells[(cells.acc == a) & (cells.kind == "access")].empty]
fig, axes = plt.subplots(1, len(TOOLCHAINS), figsize=(7.16, 0.21 * len(accessors) + 1.0), sharey=True,
                         sharex=True)
offsets = np.linspace(-0.3, 0.3, len(CONTEXTS))
for ax, tc in zip(axes, TOOLCHAINS):
    for r in range(len(accessors)):
        if r % 2 == 0:
            ax.axhspan(r - 0.5, r + 0.5, color="#f6f6f6", zorder=0, linewidth=0)
    for (ctx, _), color, marker, dy in zip(CONTEXTS.items(), COLORS, MARKERS, offsets):
        for r, acc in enumerate(accessors):
            c = cell(tc, acc, ctx, "access")
            if c is None:
                continue
            ax.plot([c.ci_lo, c.ci_hi], [r + dy, r + dy], color=color, linewidth=1.0, zorder=2,
                    solid_capstyle="butt")
            ax.plot(c["median"], r + dy, marker=marker, color=color, markersize=3.6, markeredgecolor="#ffffff",
                    markeredgewidth=0.4, linestyle="none", zorder=3)
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(FixedLocator([0.2, 0.5, 1, 2, 5, 10, 20, 50, 100]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_title(f"{TC_NAME[tc]} ({OMP_RUNTIME[tc]})", fontsize=6.8, pad=3)
    ax.set_ylim(len(accessors) - 0.5, -0.5)
    ax.set_yticks(range(len(accessors)), [ACCESSORS[a] for a in accessors])
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", length=2, width=0.4)
    ax.grid(axis="x", which="major", color=GRID, linewidth=0.5, zorder=1)
    ax.set_axisbelow(True)
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#bbbbbb")
    ax.spines["bottom"].set_linewidth(0.5)
n_proc = int(cells[(cells.kind == "access") & (cells.threads == 1)].n.max())
axes[1].set_xlabel("nanoseconds per access, one thread (median of "
                   + (f"{n_proc} processes" if n_proc > 1 else "30 repetitions")
                   + ", 95% confidence interval; log scale)")
handles = [Line2D([], [], marker=mk, color=col, markersize=4, linewidth=1.0, markeredgecolor="#ffffff",
                  markeredgewidth=0.4, label=label)
           for (_, label), col, mk in zip(CONTEXTS.items(), COLORS, MARKERS)]
fig.legend(handles=handles, loc="lower center", ncol=len(CONTEXTS), frameon=False, fontsize=6.0,
           handlelength=1.6, columnspacing=1.2, bbox_to_anchor=(0.5, 0.0))
fig.tight_layout(rect=(0, 0.07, 1, 1), w_pad=0.8)
fig.savefig(f"{OUT}/e9_access.pdf")
fig.savefig(f"{OUT}/e9_access.png", dpi=220)
if len(failed):
    print("not built:", ", ".join(failed.config))
