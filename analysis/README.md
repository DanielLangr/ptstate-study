# Analysis

Scripts that read `results/` and produce the tables and figures. Tables and figures are never edited by hand.
Each script uses the newest complete run of its experiment on the *primary* machine (`common.latest_run`) and
writes into `out/` (CSV and a LaTeX `booktabs` tabular for tables, PDF for figures).

The primary machine is named in `common.py` (`fitdlhp`); the environment variable `ANALYSIS_PRIMARY` names
another one. For every other machine that has a complete run of every experiment, `make.sh` runs the scripts
once more on the newest runs of that machine (`ANALYSIS_MACHINE=<machine>`) and writes into `out-<machine>/`,
which is kept in Git as well (`out-dlexpertbook/`; E10 ran on the primary machine only). These tables serve
to tell the outcomes that depend on the machine (number of CPUs, timing) from those that do not.

`make.sh` regenerates everything (or only the scripts given as arguments) in the Python image `ptstate/py`:

```bash
analysis/make.sh
```

```bash
analysis/make.sh e2.py
```

| Script  | Output                              | Content                                                     |
|---------|-------------------------------------|-------------------------------------------------------------|
| `e1.py` | `out/e1_openmp.*`, `out/e1_pause.*`, `out/e1_other.*` | Mapping of API-level threads to OS threads (E1).             |
| `e2.py` | `out/e2_cells.csv`, `out/e2_summary.*`, `out/e2_grid.*` | Thread-local mechanisms across thread sources (E2): instances created and destroyed. |
| `e3.py` | `out/e3_cells.csv`, `out/e3_forms.*`, `out/e3_dlclose.*`, `out/e3_dup.*`, `out/e3_big_tls.*`, `out/e3_odr.*` | Library forms, linking, TLS models and `dlopen`/`dlclose` (E3). |
| `e4.py` | `out/e4_cells.csv`, `out/e4_openmp.*`, `out/e4_threads.*`, `out/e4_plugins.*` | Mixed runtimes in one process (E4): which runtime serves a library, thread counts, plugins loaded with `dlopen`. |
| `e5.py` | `out/e5_cells.csv`, `out/e5_strategies.*`, `out/e5_protocols.*`, `out/e5_forms.csv`, `out/e5_grid.pdf`, `out/e5_grid.png` | Strategies for per-thread state x program scenarios (E5): the criteria that fail (in at least one repetition) per strategy, scenario, and protocol; the cells in which another library form differs from the reference. |
| `e6.py` | `out/e6_cells.csv`, `out/e6_stack.*` | Nested libraries (E6): initializations of the global table, per-thread states created and released, uses of missing state. |
| `e7.py` | `out/e7_cells.csv`, `out/e7_cache.*`, `out/e7_partial.*` | Task level and API-thread level (E7): references held across task scheduling points, stale partial results. |
| `e8.py` | `out/e8_cells.csv`, `out/e8_inherit.*`, `out/e8_register.*` | Per-thread execution state (E8): what runtime threads inherit from the main thread; registration with a runtime. |
| `e9.py` | `out/e9_cells.csv`, `out/e9_access.*` (table and figure), `out/e9_kernel.*`, `out/e9_threads.*`, `out/e9_layout.*` | Cost of accessing per-thread state (E9): medians over the processes and confidence intervals per accessor, context, and toolchain; 8 threads relative to 1; share of the processes slowed down by their memory layout. |
| `e10.py` | `out/e10_runs.csv`, `out/e10_success.*`, `out/e10_rates.csv`, `out/e10_tokens.*`, `out/e10_token_tests.csv`, `out/e10_failures.csv`, `out/e10_design.*`, `out/e10_sensitivity.csv`, `out/e10_pilot.csv` | Evaluation of the guidelines with coding agents (E10, `agent-eval/`): portable and local success per configuration, task, and condition with exact tests and intervals; tokens, cost, and time; the kinds of failures; the mechanisms of the solutions; the comparison of success with only misbehaviour counted as failure and without the sessions at the time limit; the outcome of the first pilot. Uses the three parts of the main campaign, which exist for the primary machine only. |

## Findings registry

`findings.yaml` lists the findings of the study (`F<experiment>.<number>`), each with a one-sentence statement
and the rows of the tables in `out/` that support it. `check-findings.py` checks that every finding still holds
in the current tables of every machine; `make.sh` runs it last. A finding, or one of its evidence items, that
is specific to some machines (measured times, the outcome of a race) names them with `machines:` and is not
checked on the others. The guidelines and the paper refer to findings by these
identifiers, so every recommendation can be traced to the configurations that show it.
