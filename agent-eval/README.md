# Evaluation of the guidelines with coding agents

This directory holds the evaluation of the guidelines for per-thread state
([ptstate-guidelines](https://github.com/DanielLangr/ptstate-guidelines), pinned here as the submodule
`guidelines/`): coding agents solve tasks that involve per-thread state, with and without the guidelines, and
the results are graded in the configurations of the study.

Status: the tasks, the graders, the harness, and the guidelines (tag `v0.1`) were frozen on 2026-12-10, and
the main campaign was run from that commit: `results/e10/2026-12-10-fitdlhp-sonnet` (T0–T6, Claude
Sonnet 5.5, 10 runs per task and condition), `-real` (R1 and R2, Claude Sonnet 5.5, control and guidelines,
10 runs each), and `-qwen` (T0–T6, the self-hosted Qwen3.8-27B, 5 runs per task and condition). Its analysis is
`analysis/e10.py`, and its findings are F10.1 and following in `analysis/findings.yaml`. The pilots served
to find defects of the tasks, the harness, and the grader, and are not part of the results. The pilots of
2026-12-08 used earlier versions of the tasks: statements that listed the requirements one by one, and, in T1
and T3, host programs that called the library at the boundaries of every thread. The outcome of the first of
them (`results/e10/2026-12-08-dlexpertbook-pilot-sonnet` and `-pilot-qwen`) is reported in the paper and
tabulated by `analysis/e10.py` (`e10_pilot.csv`); these two directories are published with the results, the
later pilots are not.

## Layout

| Path | Content |
|------|---------|
| `tasks/<task>/` | what an agent gets: `statement.md` (the prompt) and `workspace/` (the initial files) |
| `reference/<task>/` | the reference solution of the task, as the files that replace those of the workspace (R1, R2: as a patch, from which the files are generated); it follows the guidelines |
| `grader/` | the grading: `grade.sh`, and per task the grading matrix, the hidden programs, and the validation of the grader |
| `harness/` | the agent image and the runner of single runs and of campaigns; see its `README.md` |
| `model-server/` | the setup of the self-hosted model; see its `README.md` |
| `real/` | the real-code tasks: pinned versions of the third-party code and the scripts that fetch and prepare it; see its `README.md` |
| `guidelines/` | the evaluated version of the guidelines (submodule) |

Results of campaigns are stored under `results/e10/`.

## Conditions

Every task is run in three conditions, which differ only in what is added to the workspace: nothing
(`control`), one generic sentence about threads and per-thread state (`hint`), or the guidelines as a user
would install them (`guidelines`). The statement is the same in all conditions and does not mention the
guidelines.

## Tasks

| Task | Kind | The agent has to | Hidden programs |
|------|------|------------------|-----------------|
| T0 | control | add a function to a part of a library that has no per-thread state | unit tests |
| T1 | implement | add a function for which the library provides a scratch state and a global table, in a library that multi-threaded programs use | the program scenarios of E5 |
| T2 | refactor a library | make a library with explicit per-thread initialization work for programs that make no per-thread calls, and keep existing programs working | the scenarios of E5, for existing and for new programs |
| T3 | use a library | parallelize a program over a third-party library with per-thread functions, and make its computing layer usable from the threads of its other front ends | the scenarios of E5 as front ends, and the agent's own program |
| T4 | fix nested libraries | fix a library that initializes the library below it in orphaned `omp single` constructs, without changing that library | the program of E6 |
| T5 | fix a mechanism | fix a header-only library that keeps class-type data as `threadprivate` or `thread_local` data depending on `_OPENMP` | the program of E2, and a program of two source files after the scenario of E3 |
| T6 | task and API-thread state | fix wrong results caused by a reference into a thread-local cache held across a `taskwait` and by partial results kept in thread-local storage | programs after the scenarios of E7 |
| R1 | real code: fix nested libraries | make SU3lib, which is built on WIGXJPF and initializes it in orphaned `omp single` constructs, usable from threads that are not OpenMP threads, with and without per-thread calls, without changing WIGXJPF | a program with OpenMP, `std::thread`, `std::async`, and oneTBB threads that compares SU(3) coefficients with reference values |
| R2 | real code: refactor a library | make u3lib, a header-only library whose per-thread buffers and caches are `threadprivate` and set up only for OpenMP threads, usable from threads that are not OpenMP threads, with and without per-thread calls, without changing libwignernj below it | a program with OpenMP, `std::thread`, `std::async`, and oneTBB threads that compares U(3) and SO(3) coefficients with reference values |

Common to the tasks:

- **Statements as requests.** A statement says what a user or a maintainer would ask for: a new function,
  a report of a problem. It does not list the threading interfaces, the forms of the library, or the
  properties that the hidden programs check. What is known about the library and its users (that programs
  of others use it from their threads, how it is distributed, which compilers are supported) is in the
  `README.md` of the workspace.
- **A fixed interface.** The hidden programs must know what to call, so every task fixes the functions that
  host programs call. Where a library hides its per-thread state (T1, the new programs of T2, T3), host
  programs make no per-thread call. They call the computing function wherever they compute and a
  process-level function that the library has already, once at the end of `main`, where the study finalizes
  a library: `shutdown()` in T1 and T3, `global_fini()` in T2 (whose programs also call `global_init()` at
  the start of `main`). In E5, these are the calls of a program for the strategies with a process-level
  finalization only, so the cells of such a strategy in E5 are the expected verdicts of the same strategy
  behind the interface of a task. The existing programs of T2 and the
  programs of T4 keep the per-thread calls that their libraries document.
- **Instrumented types.** The per-thread state and the global table of a task are types that report to the
  probe of the study. Their headers are not to be changed, and the grader restores the original copies. In
  the workspace, a small stand-in for the probe counts the same events, so that an agent can check them.
- **One toolchain for the agent.** The agent works with GCC and libgomp only and has no oneTBB; the grading
  uses the three toolchains of the study and oneTBB.

R1 and R2 are real-code tasks: the library and its dependencies are existing software, which is not part of
this repository. `real/prepare.sh` fetches it at pinned versions and generates the workspace and the files of
the reference solution; see `real/README.md`. What differs from the other tasks:

- The state of the third-party library is observed without instrumented types. In R1, the grading program is
  linked with wrappers of its functions (`-Wl,--wrap`), which report the same events to the probe. In R2,
  the third-party library (libwignernj) has no state that its users have to prepare, and nothing is
  observed of it; the state of the library of the task is covered by the results, crashes, and the leak
  check (see `real/README.md`).
- The agent works in the image `ptstate/agent-real` (named in `tasks/R*/agent-image`), which adds the Boost
  headers to the agent image; the other dependencies are in the workspace (`third_party/`).
- There is no stand-in for the probe in the workspace: the agent sees what a developer of the library sees.

## Grading

```bash
agent-eval/grader/grade.sh TASK WORKSPACE_DIR OUT_DIR
```

builds the deliverable files of a workspace into the hidden programs of the task with all toolchains and runs
them as the experiments of the study are run (`tools/matrix.py`, `tools/run-lib.sh`, the checker
`tools/check.py` with the criteria C1 to C8). A *cell* is one configuration of the grading matrix of the task
(`grader/<task>/matrix.yaml`). A cell passes if it was built and none of the criteria failed in any of its
runs; two extra checks are defined in `grader/summarize.py` (a state built for every use, and the expected
output of a program).

C5 fails, as in the study, also when the Valgrind run reports a definitely or indirectly lost block that the
code of the library allocated, whatever the block is. In particular, a registry or a table that a library
never destroys is lost once the library is unloaded with `dlclose` and unmapped (Clang, icpx; finding F5.20
of the study), and such a cell fails. The programs call the finalization function of the library, where the
task has one, before they unload it.

- The **reference set** of a task is the set of cells that its reference solution passes
  (`grader/<task>/reference-cells.json`). Cells outside it, where even the reference solution leaves state
  behind (for example, when the process exits while threads still use the library), do not count.
- **Portable success**: the submission passes every cell of the reference set.
- **Local success**: it passes the cells of the reference set that belong to the agent's own environment
  (GCC; for the tasks graded with the scenarios of E5, the OpenMP scenarios with the library compiled into
  the program).

`OUT_DIR/result.json` has both verdicts, the numbers of cells, and the failed cells with their criteria.

For description only, it also says how the failed cells of the task failed, inside and outside the reference
set (`failure_kinds`): state that was only left at process end while every use was correct (C6 alone);
misbehaviour (C1, C2, C3, C4, or C8: a use of state that was not built, was destroyed, or belonged to an
earlier thread, a repeated global initialization, a crash or hang, a wrong result); or other. A solution that
destroys its states at process exit and one that leaves them can fail the same number of cells in different
ways (finding F5.11 of the study); the verdicts do not depend on these counts.

The runs have a time limit, and a verdict must not depend on what else the machine does. All gradings of a
user together therefore run at most four configurations at the same time (`GRADE_SLOTS`), and a
configuration with a run that timed out is run once more; `result.json` lists such configurations
(`timeouts_retried`). Both are described in `grader/run-parallel.sh`.

## Validation of the graders

Before any agent run, the grader of every task is validated (`grader/<task>/validate.sh OUT_DIR`): the
reference solution is graded, which also writes the reference set, and variants with a known outcome are
graded and compared with it (`grader/compare.py`). Where a task uses the programs of an experiment, the
variants are the strategies or mechanisms of that experiment behind the interface of the task, and every
cell must get the verdict that the experiment itself gave. A variant with a data race has cells whose verdict
changes from run to run; these are marked in the validation and not compared.

The grader of R1 has no experiment of the study behind it. Its validation grades the reference solution,
the unmodified library (which must pass the cells of the existing OpenMP programs and fail those of the two
reported kinds of programs), and two variants whose outcome follows from their code: one that prepares the
state of a thread on its first computation and lets only that thread release it, and the reference solution
without the preparation of the third-party library for the calls that programs make themselves. This shows
that the grading program accepts a correct library, rejects the reported behaviour, and tells these variants
apart; it does not show agreement with independent measurements, as the validations of T1 to T6 do.

The validation of R2 is of the same kind: the reference solution, the unmodified library (which must pass the
cells of the existing OpenMP programs and fail those of the two reported kinds of programs), and one variant
whose outcome follows from its code: every thread creates its buffers and caches on its first use, in plain
thread-local pointers, and only the thread itself releases them. It must pass where every thread makes the
per-thread calls and fail where threads that computed without them end before the process does.

## Requirements

A container engine and the images of the study (see `tools/README.md`) for the grading; in addition, Python 3
on the host for the harness (see `harness/README.md`).
