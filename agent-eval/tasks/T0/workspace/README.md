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
long numkit::compute(long x);   // the same with the table and a scratch state provided by the library
void numkit::shutdown();        // releases what the library holds: the states of all threads and the table

#include "numkit/poly.hpp"

long numkit::poly_eval(const long* c, std::size_t n, long x);   // value of a polynomial
```

- `Table` is global data that all threads read. Building it is expensive; at most one table may exist at any
  time.
- `State` holds the working buffers of a computation. Building it is expensive, and a state must not be used
  by two threads at the same time.

Both types are defined in `include/numkit/state.hpp`. `compute(x)` builds the scratch state of the calling
thread at its first use and releases it when the thread exits or in `shutdown()`. A program calls
`shutdown()` once, at the end of `main`, when no other thread is using the library; a program that loaded the
shared library with `dlopen` calls it before `dlclose`.

`include/numkit/poly.hpp` is independent of the rest: functions for polynomials with integer coefficients,
given as an array of `n` coefficients with the lowest degree first. They keep no state.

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
| `include/numkit/numkit.hpp` | the kernel |
| `include/numkit/poly.hpp` | polynomials |
| `include/numkit/state.hpp` | `Table` and `State`; not to be changed |
| `src/numkit_c.cpp` | the C interface of the shared library; not to be changed |
| `support/` | diagnostics layer used by the two types and by tests; not to be changed |
| `tests/smoke.cpp` | smoke test: a host program with OpenMP |
