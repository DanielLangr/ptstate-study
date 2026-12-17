# ptstate-study

![Language: C++](https://img.shields.io/badge/Language-C%2B%2B-00599C?logo=cplusplus&logoColor=white)
![Platform: Linux](https://img.shields.io/badge/Platform-Linux-555555?logo=linux&logoColor=white)
![Containers: Docker | Podman](https://img.shields.io/badge/Containers-Docker_%7C_Podman-2496ED?logo=docker&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)
![Focus: Per-thread state | Threading APIs | Reproducibility](https://img.shields.io/badge/Focus-Per--thread_state_%7C_Threading_APIs_%7C_Reproducibility-8A2BE2)

Experimental study of per-thread state in C++ programs and libraries across threading APIs and their
implementations.

*Per-thread state* is thread-local data together with the per-thread initialization and finalization that build
and release it. The study examines how such state behaves when a program and the libraries it uses rely on
different threading APIs (OpenMP, C++ threads, POSIX threads) and on different implementations of them, and
which ways of managing the state work in all cases.

All libraries and programs in the study are synthetic: they are written for the study and reduced to the
per-thread state under test. The threading APIs and their implementations come from container images, so the
study does not depend on what is installed on the host.

## What the study varies

- **Thread-local mechanism:** C++ `thread_local`, OpenMP `threadprivate`, C `_Thread_local` or the
  compiler-specific `__thread`, POSIX thread-specific data keys or C11 `tss_t`, a data structure of a threading
  library.
- **Data type:** trivial type or class type with a constructor and a destructor.
- **Strategy:** explicit per-thread initialization and finalization, lazy creation at first use, or
  library-owned state with one process-level finalization.
- **Library form:** header-only, static library, shared library.
- **Threading APIs** used by the program and by the library, and their **implementations** (compilers and
  runtimes).
- **Thread lifecycle:** threads created through an API, and OS-level threads reused by a runtime.

## Layout

| Path          | Content                                                                              |
|---------------|--------------------------------------------------------------------------------------|
| `toolchains/` | One pinned Dockerfile per toolchain (compiler and runtimes).                         |
| `images/`     | Helper images: the run-time image of all configurations and the Python image.        |
| `probe/`      | Small header that records per-thread events (construction, destruction, init, fini). |
| `libs/`       | Library-side variants of per-thread state.                                           |
| `programs/`   | Program-side scenarios, one per threading pattern.                                   |
| `matrix/`     | The combinations of library, program, and toolchains to run.                         |
| `tools/`      | Scripts that build the images, run the matrix, and check and collect the results.    |
| `bench/`      | Microbenchmarks of the cost of accessing per-thread state.                           |
| `analysis/`   | Scripts that turn the results into tables and figures; the tables and figures of the paper in `analysis/out/`. |
| `agent-eval/` | Evaluation of the guidelines derived from this study with AI coding agents (E10).    |
| `results/`    | Not in this repository: one's own runs, or the results of the paper (see below).     |

The results of the runs that the paper reports are in a separate repository,
[ptstate-study-results](https://github.com/DanielLangr/ptstate-study-results) (about 1.1 GB), so that a clone of
this one stays small. Matching states of the two repositories carry the same tag.

## Reproducing the study

Requirements: Linux and a container engine (Docker, Podman, or `wslc`). No compiler or runtime needs to be
installed on the host; every toolchain is a container image built from a Dockerfile in `toolchains/`.

The evaluation with coding agents (E10) also needs the evaluated version of the guidelines, which is pinned as
the Git submodule `agent-eval/guidelines`: clone with `git clone --recurse-submodules`, or run
`git submodule update --init` in an existing clone. The other experiments and the analysis do not need it.

Build the toolchain images and check them:

```bash
tools/build-toolchains.sh
```

```bash
tools/check-toolchain.sh gcc-15 clang-22 icx-2026.2
```

The container engine is selected automatically; set `CONTAINER_ENGINE` to `docker`, `podman`, or `wslc` to
choose one. See [toolchains/README.md](toolchains/README.md) for the available toolchains.

Build the helper images (the run-time image and the Python image used by the tools):

```bash
tools/build-images.sh
```

Run an experiment (for example E1) and check the checker on its controls (E0):

```bash
tools/run-experiment.sh e1
```

```bash
tools/run-experiment.sh e0
```

See [tools/README.md](tools/README.md) for the steps and the output of a run, and
[agent-eval/README.md](agent-eval/README.md) for the evaluation with coding agents.

## Reproducing the tables and figures of the paper

Fetch the results of the paper into `results/` and regenerate the tables, figures, and the check of all
findings (in the Python image, see above):

```bash
tools/fetch-results.sh
```

```bash
analysis/make.sh
```

`analysis/out/` (the machine `fitdlhp`) and `analysis/out-dlexpertbook/` then match the committed tables, and
`analysis/check-findings.py` reports that every finding holds. See [analysis/README.md](analysis/README.md).

## Related projects

- [ptstate-guidelines](https://github.com/DanielLangr/ptstate-guidelines) — guidelines for
  managing per-thread state, derived from the results of this study and provided in a form designed primarily
  for AI coding agents.

## Publication and citing

The study is described in the following paper, which is under review:

> D. Langr, "Managing Per-Thread State in C++ Across Threading APIs and Implementations: An Experimental Study
> and Guidelines."

The reference will be given here once the paper is available. Until then, please cite this repository
(see [CITATION.cff](CITATION.cff)).

<!-- After posting the preprint: add its reference (arXiv identifier, year, DOI 10.48550/arXiv.<id>) and a
     BibTeX entry; after publication: the journal reference; and the DOI of the archived version of this
     repository (Zenodo). -->

## License

MIT, see [LICENSE](LICENSE).
