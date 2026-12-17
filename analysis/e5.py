#!/usr/bin/env python3
"""E5: strategies for managing per-thread state x program scenarios.

Writes into analysis/out/:

  e5_cells.csv       one row per configuration: the criteria that fail in at least one repetition (and
                     those that fail only in some), whether runs hung, stability
  e5_grid.pdf/.png   strategy x scenario (protocol "boundary"): the most severe outcome over the three
                     toolchains and over the header-only and shared forms
  e5_strategies.*    one row per strategy: in how many scenarios it meets all criteria, which criteria it
                     fails, differences of the other library forms, external effects (C7)
  e5_external.csv    one row per strategy: per toolchain, the scenarios in which the external effect of
                     releasing the state is lost (C7)
  e5_forms.csv       the cells in which another form of the library (shared, loaded with dlopen and
                     unloaded, built by another toolchain than the program) fails other criteria than the
                     reference (header-only; for a library of another toolchain: shared, both toolchains)
                     Two kinds of outcomes depend on a race with the end of the process and are not
                     compared in detail (see "normalized" below).
  e5_valgrind.csv    the Valgrind runs in which states are left and none is lost: in how many of them
                     Valgrind reports a definitely or indirectly lost block of the study's code
  e5_protocols.*     strategies with per-thread calls: protocol "boundary" versus "naive" (OpenMP) and
                     "observer" (oneTBB, parallel algorithms)

Criteria (tools/check.py): C1 no use of uninitialized state, C2 global initialization once, C3 no crash or
hang, C4 correct results, C5 no per-thread object lost, C6 no per-thread object left at the end, C7
external effect of the finalization done for every thread, C8 no stale state.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch, Rectangle

from common import OUT, TOOLCHAINS, load, save

STRATEGIES = {
    "explicit": "explicit init/fini (not idempotent)",
    "explicit_idem": "explicit init/fini (idempotent)",
    "omp_single": "init/fini with orphaned omp single",
    "c_cleanup": "lazy __thread pointer + explicit cleanup",
    "tl_reset": "thread_local + global ensure + reset",
    "lazy_ptr": "lazy __thread pointer, never freed",
    "lazy_tl": "lazy thread_local object",
    "lazy_pkey": "lazy + POSIX key destructor",
    "tbb_ets": "tbb::enumerable_thread_specific",
    "owned": "library-owned + finalize",
    "owned_gen": "library-owned + finalize + generations",
    "adapter": "adapter over explicit-state API",
}
SCENARIOS = {
    "omp_seq": "OpenMP after sequential use", "omp": "OpenMP regions", "omp_nested": "OpenMP nested regions",
    "omp_tasks": "OpenMP tasks", "omp_pause": "OpenMP with pause", "std_omp": "std::threads running OpenMP",
    "std_batches": "std::thread batches", "std_detached": "detached std::threads", "async": "std::async",
    "pthread_exit": "pthread_exit", "tbb": "oneTBB", "par": "parallel algorithms",
    "exit_in_worker": "exit() in a thread", "late_use": "use after main",
    "late_use_nofin": "after main, not finalized",
    "exit_busy_nofin": "threads busy at exit", "exit_busy": "busy at exit, finalized",
}
# The scenarios that do not end in main with no other thread using the library (the last columns).
EXIT_SCENARIOS = ["exit_in_worker", "late_use", "late_use_nofin", "exit_busy_nofin", "exit_busy"]
TC_SHORT = {"gcc-15": "G", "clang-22": "C", "icx-2026.2": "I"}
CRITERIA = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
INCORRECT = {"C1", "C2", "C3", "C4", "C8"}  # the program misbehaves
LOST = {"C5", "C7"}                         # a per-thread object or its external effect is lost

verdicts = load("e5", "verdicts")
if "lib_tc" not in verdicts.columns:
    verdicts["lib_tc"] = ""
for k in ["proto", "form", "ext", "tc", "lib_tc", "strat", "scen"]:
    verdicts[k] = verdicts[k].map(lambda x: "" if pd.isna(x) else str(x).removesuffix(".0"))
runs = load("e5", "runs")
hung = runs[runs.timeout.fillna(0) != 0].groupby("config").size()

cells = []
for _, v in verdicts.iterrows():
    cell = {k: v[k] for k in ["config", "strat", "scen", "proto", "form", "ext", "tc", "lib_tc", "status"]}
    if v.status != "done":
        cell["failed"] = "does-not-build"
    else:
        cell["failed"] = " ".join(c for c in CRITERIA if v[c] in ("fail", "mixed"))
    cell["sometimes"] = " ".join(c for c in CRITERIA if v[c] == "mixed")
    cell["hung_runs"] = int(hung.get(v.config, 0))
    cell["stable"] = v.stable
    for c in CRITERIA:
        cell[c] = v[c]
    cells.append(cell)
cells = pd.DataFrame(cells)
save(cells.set_index("config"), "e5_cells", latex=False)


def failed(strat, scen, proto="boundary", form="header", ext="0", tcs=TOOLCHAINS):
    """The failing criteria per toolchain: {toolchain: set}, only for the toolchains that were run."""
    c = cells[(cells.strat == strat) & (cells.scen == scen) & (cells.proto == proto) & (cells.form == form)
              & (cells.ext == ext)]
    return {tc: set(c[c.tc == tc].iloc[0].failed.split()) for tc in tcs if not c[c.tc == tc].empty}


def severity(sets):
    union = set().union(*sets.values()) if sets else set()
    if not sets:
        return "not run"
    if union & INCORRECT:
        return "incorrect"
    if union & LOST:
        return "lost"
    if union:
        return "left"
    return "pass"


def describe(sets):
    """Failing criteria in words, per toolchain where they differ."""
    if not sets:
        return "not run"
    if len({frozenset(s) for s in sets.values()}) == 1:
        s = next(iter(sets.values()))
        return " ".join(sorted(s)) if s else "none"
    return "; ".join(f"{TC_SHORT[tc]}: {' '.join(sorted(s)) or 'none'}" for tc, s in sets.items())


# Outcomes that depend on a race with the end of the process differ between runs and machines, so they are
# not compared in detail between the forms of a library:
#   - in the scenarios in which threads use the library while the process exits, which of the criteria of
#     an incorrect run fail (C1-C4) and whether state is left besides;
#   - with the workers of oneTBB, which are not waited for at process exit, whether a state that is never
#     released counts as lost (its worker ended before the process, C5) or only as left (C6).
RACING_SCENARIOS = ["exit_busy_nofin", "exit_busy"]
ONETBB_SCENARIOS = ["tbb", "par"]


def normalized(criteria, scen):
    criteria = set(criteria)
    if scen in RACING_SCENARIOS and criteria & INCORRECT:
        return {"incorrect"}
    if scen in ONETBB_SCENARIOS and "C6" in criteria:
        criteria.discard("C5")
    return criteria


def reference(c):
    """The failing criteria that a cell of another form is compared with, as a list of sets."""
    if c.form == "mixed":  # shared library of the same toolchain as the program, and as the library
        return [failed(c.strat, c.scen, form="shared", tcs=[tc]).get(tc) for tc in (c.tc, c.lib_tc)]
    return [failed(c.strat, c.scen, tcs=[c.tc]).get(c.tc)]


other = cells[(cells.form != "header") & (cells.proto == "boundary") & (cells.ext == "0")]
form_rows = []
for _, c in other.iterrows():
    refs = [r for r in reference(c) if r is not None]
    mine = normalized(c.failed.split(), c.scen)
    if refs and all(mine != normalized(r, c.scen) for r in refs):
        form_rows.append({"config": c.config, "strat": c.strat, "scen": c.scen, "form": c.form, "tc": c.tc,
                          "lib_tc": c.lib_tc, "failed": c.failed or "none",
                          "reference": " | ".join(" ".join(sorted(r)) or "none" for r in refs)})
forms = pd.DataFrame(form_rows, columns=["config", "strat", "scen", "form", "tc", "lib_tc", "failed", "reference"])
save(forms.set_index("config"), "e5_forms", latex=False)


def mixed_differences(strat):
    n = len(cells[(cells.strat == strat) & (cells.form == "mixed")])
    return "not run" if n == 0 else f"{len(forms[(forms.strat == strat) & (forms.form == 'mixed')])}/{n}"


def external_lost(ext, tc):
    """In how many of the scenarios run with an external effect the effect is lost with a toolchain."""
    ran = [s[tc] for s in ext.values() if tc in s]
    return f"{sum('C7' in s for s in ran)}/{len(ran)}" if ran else "not run"


strategies = [s for s in STRATEGIES if not cells[cells.strat == s].empty]
scenarios = [s for s in SCENARIOS if not cells[cells.scen == s].empty]

# ---- Table: strategies -------------------------------------------------------------------------------
rows = {}
for strat in strategies:
    grid = {scen: failed(strat, scen) for scen in scenarios}
    grid = {scen: s for scen, s in grid.items() if s}
    sev = {scen: severity(s) for scen, s in grid.items()}
    everywhere = sorted(set().union(*[set().union(*s.values()) for s in grid.values()])) if grid else []
    hangs = cells[(cells.strat == strat) & (cells.proto == "boundary") & (cells.form == "header")
                  & (cells.ext == "0") & (cells.hung_runs > 0)].scen.nunique()
    differs = {form: sum(1 for scen in grid if failed(strat, scen, form=form)
                         and {tc: normalized(v, scen) for tc, v in failed(strat, scen, form=form).items()}
                         != {tc: normalized(v, scen) for tc, v in grid[scen].items()})
               for form in ["shared", "dlopen"]}
    ran = {form: any(failed(strat, scen, form=form) for scen in grid) for form in ["shared", "dlopen"]}
    ext = {scen: failed(strat, scen, ext="1") for scen in scenarios}
    ext = {scen: s for scen, s in ext.items() if s}
    rows[STRATEGIES[strat]] = {
        "scenarios meeting all criteria": f"{sum(v == 'pass' for v in sev.values())}/{len(sev)}",
        "only state left at the end (C6)": sum(v == "left" for v in sev.values()),
        "objects or effects lost (C5, C7)": sum(v == "lost" for v in sev.values()),
        "incorrect (C1-C4, C8)": sum(v == "incorrect" for v in sev.values()),
        "of these, hangs": hangs,
        "criteria failed": " ".join(everywhere) or "none",
        "scenarios that differ as a shared library": differs["shared"] if ran["shared"] else "not run",
        "loaded with dlopen and unloaded": differs["dlopen"] if ran["dlopen"] else "not run",
        "built by another toolchain (cells)": mixed_differences(strat),
        **{f"external effect lost (C7; {TC_SHORT[tc]})": external_lost(ext, tc) for tc in TOOLCHAINS},
    }
table = pd.DataFrame(rows).T
table.index.name = "strategy"
save(table, "e5_strategies")
print(table.to_string(), "\n")

# ---- Table: external effects ------------------------------------------------------------------------
# Per strategy and toolchain, the scenarios in which the external effect of releasing the state is lost
# (C7; header-only form, protocol "boundary"), and how many of them are exit scenarios. "without the effect"
# counts the cells in which the effect is lost although the same configuration without the effect neither
# loses nor leaves a state (C5, C6); an effect can be lost only where a state is not released.
rows = {}
for strat in strategies:
    row = {}
    unexplained = 0
    for tc in TOOLCHAINS:
        ran = {scen: failed(strat, scen, ext="1", tcs=[tc]).get(tc) for scen in scenarios}
        ran = {scen: s for scen, s in ran.items() if s is not None}
        lost = [scen for scen, s in ran.items() if "C7" in s]
        short = TC_SHORT[tc]
        row[f"lost ({short})"] = f"{len(lost)}/{len(ran)}" if ran else "not run"
        row[f"of these, exit scenarios ({short})"] = sum(scen in EXIT_SCENARIOS for scen in lost) if ran else ""
        row[f"scenarios ({short})"] = " ".join(lost) if ran else ""
        for scen in lost:
            plain = failed(strat, scen, tcs=[tc]).get(tc, set())
            unexplained += not plain & {"C5", "C6"}
    row["lost although released without the effect"] = unexplained
    rows[STRATEGIES[strat]] = row
external = pd.DataFrame(rows).T
external.index.name = "strategy"
save(external, "e5_external", latex=False)
print(external.to_string(), "\n")

# ---- Table: Valgrind and states that are left -------------------------------------------------------
# The Valgrind runs in which, by the recorded events, states are left at the end of the process and none
# is lost (every state of a thread that ended was released), and in how many of them Valgrind reports a
# definitely or indirectly lost block allocated by the study's code. The runs in which the pointer to a
# block is lost are counted separately. Where a pointer is overwritten, the lost block is the earlier
# global table or state. Where a library that creates its global table at the first use and never destroys
# it (lazy_ptr, c_cleanup) is unloaded and unmapped, the lost block is the table: its only pointer is a
# static variable of the library. dlclose unmaps the libraries built by Clang and icpx; the library built
# by GCC stays mapped (E3).
# (tools/check.py lets such a report fail C5, so the runs are selected by the events, not by C5.)
LAZY_TABLE = ["lazy_ptr", "c_cleanup"]
UNMAPPED_BY_DLCLOSE = ["clang-22", "icx-2026.2"]
vg = runs[(runs["mode"] == "valgrind") & runs.remaining.notna() & runs.vg_lost_study.notna()]
left = vg[(vg.remaining > 0) & (vg.lost == 0)]
table_again = left.C2 == "fail"
state_again = (left.strat == "explicit") & (left.proto == "naive") & ~table_again
table_unmapped = (left.strat.isin(LAZY_TABLE) & left.tc.isin(UNMAPPED_BY_DLCLOSE)
                  & (left["n_x_dlclose"].fillna(0) > 0) & ~table_again & ~state_again)
groups = {
    "no pointer lost": left[~table_again & ~state_again & ~table_unmapped],
    "global table initialized again (C2 fails)": left[table_again],
    "state replaced by a repeated per-thread initialization (S1, protocol naive)": left[state_again],
    "global table never destroyed, unmapped with the library (Clang, icpx)": left[table_unmapped],
}
valgrind = pd.DataFrame({name: {"Valgrind runs": len(g),
                                "with definitely or indirectly lost blocks of the study": int((g.vg_lost_study > 0).sum()),
                                "without": int((g.vg_lost_study == 0).sum())}
                         for name, g in groups.items()}).T
valgrind.index.name = "runs with states left and none lost"
save(valgrind, "e5_valgrind", latex=False)
print(valgrind.to_string(), "\n")

# ---- Table: protocols --------------------------------------------------------------------------------
rows = {}
for strat in strategies:
    for scen in scenarios:
        alt = {p: failed(strat, scen, proto=p) for p in ["naive", "observer"]}
        for proto, sets in alt.items():
            if sets:
                rows[(STRATEGIES[strat], SCENARIOS[scen], proto)] = {
                    "boundary": describe(failed(strat, scen)), "this protocol": describe(sets)}
if rows:
    protocols = pd.DataFrame(rows).T
    protocols.index.names = ["strategy", "scenario", "protocol"]
    save(protocols, "e5_protocols", latex=False)
    flat = protocols.copy()
    flat.index = [", ".join(i) for i in flat.index]
    flat.index.name = "strategy, scenario, protocol"
    save(flat, "e5_protocols")
    print(protocols.to_string(), "\n")

# ---- Figure: strategy x scenario ---------------------------------------------------------------------
# One outcome per cell: the most severe over the three toolchains and over the header-only and shared forms
# (the criteria that fail in each configuration are in e5_cells.csv). Status colours, the same as in the
# figure of e2.py (light blue, yellow, orange, and red); every cell also carries its meaning as text.
GRID_FORMS = ["header", "shared"]
MARK = {"pass": "✓", "left": "left", "lost": "lost", "incorrect": "!", "not run": ""}
FILL = {"pass": "#84b9f3", "left": "#f7eca1", "lost": "#f7a964", "incorrect": "#e96767", "not run": "#efefef"}
INK = {"pass": "#0b0b0b", "left": "#0b0b0b", "lost": "#0b0b0b", "incorrect": "#0b0b0b", "not run": "#0b0b0b"}
plt.rcParams.update({"font.size": 6.5, "font.family": "DejaVu Sans", "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(7.16, 0.17 * len(strategies) + 1.55))
for r, strat in enumerate(strategies):
    for c, scen in enumerate(scenarios):
        sev = severity({(form, tc): s for form in GRID_FORMS
                        for tc, s in failed(strat, scen, form=form).items()})
        ax.add_patch(Rectangle((c, r), 1, 1, facecolor=FILL[sev], edgecolor="#ffffff", linewidth=1.0))
        text = MARK[sev]
        ax.text(c + 0.5, r + 0.5, text, ha="center", va="center", color=INK[sev],
                fontsize=6.0 if len(text) == 1 else 4.8)
first_exit = min((c for c, scen in enumerate(scenarios) if scen in EXIT_SCENARIOS), default=None)
if first_exit:  # a rule between the regular and the exit scenarios
    ax.plot([first_exit, first_exit], [-0.15, len(strategies) + 0.15], color="#555555", linewidth=0.9,
            clip_on=False)
ax.set_xlim(0, len(scenarios))
ax.set_ylim(len(strategies), 0)
# The strategies are numbered S1, S2, ... in the order of STRATEGIES (the figure only; tables use the names).
ax.set_yticks([r + 0.5 for r in range(len(strategies))],
              [f"S{list(STRATEGIES).index(s) + 1}: {STRATEGIES[s]}" for s in strategies])
ax.set_xticks([c + 0.35 for c in range(len(scenarios))], [SCENARIOS[s] for s in scenarios], rotation=38,
              ha="left", rotation_mode="anchor")
ax.xaxis.tick_top()
ax.tick_params(length=0, pad=2)
ax.tick_params(axis="y", pad=5)  # a small space between the row labels and the grid
for side in ax.spines.values():
    side.set_visible(False)
handles = [Patch(facecolor=FILL[k], edgecolor="none", label=label) for k, label in
           [("pass", "✓ all criteria met"), ("left", "state left at the end (C6)"),
            ("lost", "object or its effect lost (C5, C7)"), ("incorrect", "! incorrect behavior (C1–C4, C8)")]]
fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.05), ncol=4, frameon=False,
           handlelength=1.2, columnspacing=1.4, fontsize=6.2)
fig.text(0.995, 0.005, "most severe outcome over GCC 15, Clang 22, and icpx 2026.2, and over header-only and "
         "shared libraries", ha="right", va="bottom", fontsize=5.5, color="#555555")
fig.tight_layout(rect=(0, 0.1, 0.93, 1))
fig.savefig(f"{OUT}/e5_grid.pdf")
fig.savefig(f"{OUT}/e5_grid.png", dpi=220)
