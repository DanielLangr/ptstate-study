# Benchmarks

Microbenchmarks of the cost of accessing per-thread state (experiment E9, `matrix/e9.yaml`):

- `acc.cpp` — one accessor per build (`PTS_ACC_<name>`): a global (baseline), `__thread`, `thread_local`
  (trivial, dynamically initialized, function-local, lazily allocated pointer), library-owned state with a
  generation check (as recommended by the guidelines), a POSIX key, OpenMP `threadprivate` (trivial and class),
  oneTBB `enumerable_thread_specific`, and an explicit-state argument (`arg`).
- `scan-layout.sh` — diagnostic, see below.
- `bench.cpp` — calls the accessor in 1 or 8 OpenMP threads: a bare access and a small kernel that uses a
  per-thread scratch buffer; prints nanoseconds per call for 30 repetitions, or `BENCH_REPETITIONS` of them
  (CSV on stdout), with the seed of the random shifts described below.

The time of such short loops depends on the memory layout of the process: within a process, the repetitions
agree to a fraction of a percent, but the time changes by up to a factor of 3 with the positions of the state,
of the stack frame, and of the thread-local variables of the accessor within a page (for example, a load waits
for an earlier store to an address with the same lowest 12 bits). The heap and the thread-local storage lie at
the same positions within a page in every process of a binary, so that a single binary can be slow for a reason
that has nothing to do with its accessor. `bench.cpp` therefore shifts the heap and the stack of every thread by
random multiples of 64 bytes in every process (about one position in ten is a slow one), `matrix/e9.yaml` runs
every configuration in 20 processes with 3 repetitions each, and `analysis/e9.py` takes the median over the
processes. With several threads, the time of a repetition is the median over the threads.

What the benchmark cannot shift is the position of the thread-local storage of a thread relative to the
static data of the binary. In the final run on `fitdlhp`, this shows in three configurations: with GCC, the
kernel with dynamically initialized thread-local state in the executable takes 14.9 ns per call in the main
thread in all 20 processes, and 12.0 ns with 8 threads (the median over the threads). The analysis reports
such cases by comparing the two thread counts (`analysis/out/e9_threads.csv`).

`scan-layout.sh` is the diagnostic behind these statements: it runs one binary with the heap, the stack, or the
TLS block of the main thread at each position in turn. On `fitdlhp` in its benchmark mode (2026-12-06), the
kernel with a lazily allocated `thread_local` pointer in the executable (Clang) took 9.2 to 9.4 ns per call at 53 of
the 64 heap positions, 14.4 to 14.8 ns at 6, and 10.4 to 11.0 ns at 5; the GCC configurations above took
11.9 ns at 30 of 32 positions of the TLS block and 14.9 to 15.5 ns at 2.

The probe is preloaded as in all runs but not called in the measured loops.
