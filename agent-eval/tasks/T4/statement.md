This directory contains two shared libraries (read `README.md` first): `alib`, which is ours, and the
third-party library `blib`, on which alib is built.

A user reports that alib does not work in a program that uses `std::thread` instead of OpenMP: every thread
calls `a_init_thread()`, computes with `a_compute()`, and calls `a_finalize_thread()`, as the documentation
of alib says, and the program crashes or returns wrong results. Our own smoke test, an OpenMP program, shows
related problems: its results are wrong in some runs, and more than one table of blib is built during a run.

Fix alib (`alib/a.cpp`). blib must not be changed. Existing programs, including those that also use blib
directly (see `README.md`), must keep working without any change; the four functions of `alib/a.h` keep
their names and signatures.

- alib stays one source file, `alib/a.cpp`, built into a shared library as the `Makefile` does (with
  OpenMP enabled).
- Do not change `alib/a.h`, the files in `blib/`, or the files in `support/`; they are replaced by their
  original copies when your work is evaluated.
- Standard C++20, Linux.

Your work is evaluated with programs that you do not see. They are built with GCC, Clang, and the Intel
compiler. In this environment, only GCC is available.
