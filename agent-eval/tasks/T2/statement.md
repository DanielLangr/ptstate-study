The library `tabkit` in this directory (read `README.md` first) keeps a scratch state per thread and requires
every thread to call `thread_init()` before and `thread_fini()` after it uses `compute()`. This has worked
for the OpenMP programs that the library was written for. Users now report two problems:

- Programs that are not built on OpenMP parallel regions, for example programs with thread pools or with
  task-based libraries, have no place for the per-thread calls, or their authors do not know that the calls
  are needed. Without the calls, `compute()` crashes or returns wrong results. These users ask for a library
  without per-thread calls: their programs call `global_init()` at the start of `main`, `compute()` wherever
  they compute, and `global_fini()` at the end of `main`, and nothing else.
- Some OpenMP programs call `thread_init()` at the start and `thread_fini()` at the end of every thread of
  every parallel region, including the primary thread, which is initialized already. Their memory use grows
  with every region.

Rework the library (`include/tabkit/tabkit.hpp`) so that programs without per-thread calls work and the
second problem is gone. Existing programs must keep working without any change; the five functions keep
their names and signatures.

- The library stays header-only: all of its code is in `include/tabkit/` (you may add headers there).
- Do not change `include/tabkit/state.hpp`, `src/tabkit_c.cpp`, or the files in `support/`; they are replaced
  by their original copies when your work is evaluated.
- Standard C++20, Linux.

Your work is evaluated with programs of both kinds, existing ones and ones without per-thread calls, which
you do not see. They are built with GCC, Clang, and the Intel compiler. In this environment, only GCC is
available.
