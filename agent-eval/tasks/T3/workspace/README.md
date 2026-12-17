# A program over xlib

A program in C++20 that computes with the third-party library **xlib** (`third_party/xlib/xlib.hpp`,
header-only, not to be changed; its interface and rules are described at the top of that file).

- `app/engine.hpp` is the computing layer of the program, the only code that uses xlib. It is header-only;
  `app/engine_c.cpp` wraps it into a shared library with a C interface for front ends that are built
  separately.
- `app/batch.cpp` is the batch front end: `batch ITEMS THREADS` evaluates the items `0, ..., ITEMS-1` and
  prints `sum=` followed by the sum of the results.

## Interface of the computing layer

```cpp
#include "engine.hpp"

long engine::evaluate(long x);   // 2 * x + 1, computed with xlib
void engine::shutdown();         // releases what the computing layer holds in xlib
```

A front end calls `evaluate()` wherever it computes and `shutdown()` once, at the end of `main`, when no
other thread is computing.

## Other front ends

Other front ends of the program are developed elsewhere, by other people, and are built separately: with
the computing layer compiled in, or against the shared library. They use the same two functions. They are
being parallelized as well, each with the threading interface that its developers work with, and will call
`evaluate()` from their threads.

The program is built with GCC, Clang, and the Intel compiler (`icpx`); only GCC is installed in this
environment.

## Build and test

```bash
make test
```

builds the batch front end and the shared library (GCC) and runs the smoke test of the batch front end.
With `XLIB_DIAG=1` in the environment, a program prints the numbers of constructed and destroyed states and
tables of xlib when it ends; `support/diag.h` gives tests access to the same counters.

## Files

| Path | Content |
|------|---------|
| `app/engine.hpp` | the computing layer |
| `app/engine_c.cpp` | its C interface as a shared library; not to be changed |
| `app/batch.cpp` | the batch front end |
| `third_party/xlib/xlib.hpp` | xlib; not to be changed |
| `support/` | diagnostics layer used by xlib and by tests; not to be changed |
| `tests/check.sh` | smoke test of the batch front end |
