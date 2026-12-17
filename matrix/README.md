# Configuration matrix

The configuration space as data. Each entry combines a library variant and its toolchain with a program
scenario and its toolchain. The tools build the artifacts of an experiment in the toolchain images and run all
its configurations in the image `ptstate/runtime`.

One file per experiment, `matrix/<experiment>.yaml`; its format is described in the docstring of
`tools/matrix.py`.

| File      | Experiment                                                                                     |
|-----------|------------------------------------------------------------------------------------------------|
| `e0.yaml` | Controls of the checker (known-good and known-bad cases); not a part of the study.             |
| `e1.yaml` | Mapping of API-level threads to OS threads (OpenMP, C++ threads, POSIX threads, oneTBB).       |
| `e2.yaml` | Thread-local mechanisms × thread sources: when and for which threads instances are created and destroyed. |
| `e3.yaml` | Library forms, linking, TLS models, `dlopen`/`dlclose`, duplicated state, ODR.                 |
| `e4.yaml` | Mixed runtimes in one process (OpenMP runtimes of different toolchains, OpenMP with oneTBB).   |
| `e5.yaml` | Strategies for managing per-thread state × program scenarios (criteria C1–C8).                 |
| `e6.yaml` | Nested libraries: a three-level stack with and without an adapter.                             |
| `e7.yaml` | Task level and API-thread level: references across task scheduling points, stale state.       |
| `e8.yaml` | Per-thread execution state: what runtime threads inherit; registration with a runtime.        |
| `e9.yaml` | Cost of accessing per-thread state (benchmarks in `bench/`).                                   |

Factor names must not coincide with column names of the processed tables (`tools/check.py` rejects them).
