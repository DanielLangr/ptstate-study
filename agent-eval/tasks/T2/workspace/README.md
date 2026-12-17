# tabkit

A small numerical kernel in C++20.

tabkit is a general-purpose library; the programs that use it are written by others. The library is
distributed in three forms: header-only (`include/tabkit/`), as a shared library with a C interface
(`src/tabkit_c.cpp`), and as the same shared library for programs that load and unload it at run time with
`dlopen` and `dlclose`. The supported compilers are GCC, Clang, and the Intel compiler (`icpx`); only GCC is
installed in this environment.

## Interface

```cpp
#include "tabkit/tabkit.hpp"

void tabkit::global_init();   // once, in main, before any other function
void tabkit::thread_init();   // in every thread, before its first compute()
long tabkit::compute(long x); // 2 * x + 1
void tabkit::thread_fini();   // in every thread, when it no longer uses the library
void tabkit::global_fini();   // once, at the end of main
```

- `Table` is global data that all threads read. Building it is expensive; at most one table may exist at any
  time.
- `State` holds the working buffers of a computation. Building it is expensive, and a state must not be used
  by two threads at the same time. `compute()` uses the state of the calling thread.

Both types are defined in `include/tabkit/state.hpp`.

## How existing programs use the library

tabkit was written for programs that are parallelized with OpenMP. Such a program calls `global_init()` and
`thread_init()` in `main` before its first use, calls `thread_init()` at the start and `thread_fini()` at
the end of every thread of a parallel region, except in the primary thread of a region when the thread that
encountered the region is initialized already, and calls `thread_fini()` and `global_fini()` at the end of
`main`. A program that loaded the shared library with `dlopen` calls `global_fini()` before `dlclose`.

## Build and test

```bash
make test
```

builds the smoke test with the header-only library and with the shared library (GCC, OpenMP) and runs both.
With `TABKIT_DIAG=1` in the environment, a program prints the numbers of constructed and destroyed states
and tables when it ends; `support/diag.h` gives tests access to the same counters.

## Files

| Path | Content |
|------|---------|
| `include/tabkit/tabkit.hpp` | the library |
| `include/tabkit/state.hpp` | `Table` and `State`; not to be changed |
| `src/tabkit_c.cpp` | the C interface of the shared library; not to be changed |
| `support/` | diagnostics layer used by the two types and by tests; not to be changed |
| `tests/smoke.cpp` | smoke test: a host program with OpenMP |
