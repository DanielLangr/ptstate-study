# alib over blib

Two shared libraries in C++20 with C interfaces:

- **blib** (`blib/`) is a third-party library with a global table and per-thread temporary arrays. It is
  not part of this project and must not be changed. Its interface and rules are in `blib/b.h`.
- **alib** (`alib/`) is our library. It computes with blib and hides blib from its users. Its interface is
  in `alib/a.h`; its only source file is `alib/a.cpp`.

## How existing programs use alib

alib was written for programs that are parallelized with OpenMP. Such a program calls `a_init_thread()` in
the main thread before its first use of alib, calls `a_init_thread()` at the start and
`a_finalize_thread()` at the end of every thread of every parallel region (also in the primary thread,
which has called `a_init_thread()` before), calls `a_finalize_thread()` in the main thread after the last
region, and calls `a_finalize()` once at the end of `main`, when all other threads that used alib have ended
or are idle workers of a runtime.

Some programs also use blib directly: their threads call `b_thread_init()`, `b_compute()`, and
`b_thread_free()` themselves, next to their calls of alib.

## Build and test

```bash
make test
```

builds both libraries and the smoke test (GCC, OpenMP) and runs it. With `BLIB_DIAG=1` in the environment,
a program prints the numbers of tables and temporary arrays of blib that were built and released when it
ends; `support/diag.h` gives tests access to the same counters.

## Files

| Path | Content |
|------|---------|
| `alib/a.cpp`, `alib/a.h` | alib |
| `blib/b.cpp`, `blib/b.h` | blib; not to be changed |
| `support/` | diagnostics layer used by blib and by tests; not to be changed |
| `tests/smoke.cpp` | smoke test: a host program with OpenMP |
