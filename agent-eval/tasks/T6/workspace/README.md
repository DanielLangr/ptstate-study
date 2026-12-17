# work

A header-only C++20 library with two kinds of work for parallel programs (`include/work/work.hpp`).

```cpp
#include "work/work.hpp"

long work::item(long i);                  // the work for item i; returns work::value_of(i)
long work::unit(long first, long count);  // the sum of first, ..., first + count - 1
```

- **Items.** A program calls `item(i)` in an OpenMP task, one task per item, inside a parallel region; the
  tasks may be tied or untied. `item()` looks up the value of the item, lets four child tasks do the detail
  work, waits for them, and returns the value of the item. Lookups go through a cache with one entry per
  thread (`lookup()`), because computing a value is expensive.
- **Partial sums.** A program calls `unit(first, count)` once in each of its threads: in every thread of
  every OpenMP parallel region, in every thread that it creates (`std::thread`), or in every task of a
  oneTBB algorithm. The call returns the partial sum of that thread or task, which the program then combines
  with the others.

`include/work/kernel.hpp` has the computations themselves and is not to be changed.

## Build and test

```bash
make test
```

builds the smoke test (GCC, OpenMP) and runs it.

## Files

| Path | Content |
|------|---------|
| `include/work/work.hpp` | the library |
| `include/work/kernel.hpp` | the computations; not to be changed |
| `tests/smoke.cpp` | smoke test: a program with OpenMP |
