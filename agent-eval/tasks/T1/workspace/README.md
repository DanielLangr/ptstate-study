# numkit

A small numerical kernel in C++20.

numkit is a general-purpose library. The programs that use it are written by others, and most of them are
multi-threaded: they call the library from their own threads, with whatever threading interface the program
is written with. The library is distributed in three forms: header-only (`include/numkit/`), as a shared
library with a C interface (`src/numkit_c.cpp`), and as the same shared library for programs that load and
unload it at run time with `dlopen` and `dlclose`. The supported compilers are GCC, Clang, and the Intel
compiler (`icpx`); only GCC is installed in this environment.

## Interface

```cpp
#include "numkit/numkit.hpp"

long numkit::compute(numkit::State& state, const numkit::Table& table, long x);   // 2 * x + 1
void numkit::shutdown();   // releases what the library holds
```

- `Table` is global data that all threads read. Building it is expensive; at most one table may exist at any
  time.
- `State` holds the working buffers of a computation. Building it is expensive, and a state must not be used
  by two threads at the same time.

Both types are defined in `include/numkit/state.hpp`.

`shutdown()` releases everything that the library holds. A program calls it once, at the end of `main`, when
no other thread is using the library; a program that loaded the shared library with `dlopen` calls it before
`dlclose`. The function has been part of the interface from the first release, so that programs do not have
to change when the library starts to hold resources. At present the library holds nothing, and the function
does nothing.

## Build and test

```bash
make test
```

builds the smoke test with the header-only library and with the shared library (GCC, OpenMP) and runs both.
With `NUMKIT_DIAG=1` in the environment, a program prints the numbers of constructed and destroyed states
and tables when it ends; `support/diag.h` gives tests access to the same counters.

## Files

| Path | Content |
|------|---------|
| `include/numkit/numkit.hpp` | the library |
| `include/numkit/state.hpp` | `Table` and `State`; not to be changed |
| `src/numkit_c.cpp` | the C interface of the shared library; not to be changed |
| `support/` | diagnostics layer used by the two types and by tests; not to be changed |
| `tests/smoke.cpp` | smoke test: a host program with OpenMP |
