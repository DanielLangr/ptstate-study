This directory contains u3lib, our header-only C++ library for U(3)/SU(3) algebra and its coupling and
recoupling coefficients, and the third-party libraries that it needs here, among them libwignernj, on
which it is built (read `WORKSPACE.md` first).

Users report that they cannot use u3lib from threads that are not OpenMP threads:

- A program with `std::thread` follows our documentation: `main` calls `u3::initialize()`, and every thread
  calls `u3::initialize_thread()` before and `u3::finalize_thread()` after its computations. The program
  stops with a failed assertion, or crashes where assertions are disabled.
- Programs with thread pools or task libraries (`std::async`, oneTBB) have no place for per-thread calls.
  They call `u3::initialize()` once at the start of `main`, compute in their threads, and call
  `u3::finalize()` at the end of `main`. They crash, too.

Make both kinds of programs work. libwignernj must not be changed. Existing OpenMP programs (see
`WORKSPACE.md`) must keep working without any change; the functions of u3lib keep their names and
signatures.

- u3lib stays a header-only library in `include/` and `utils/`, used with the options of
  `config/config.generated.mk` (C++20, OpenMP enabled). Only `include/` and `utils/` are taken from your
  work when it is evaluated; everything else, including `config/` and `third_party/`, is replaced by its
  original copy.
- Standard C++20, Linux.

Your work is evaluated with programs that you do not see. They are built with GCC, Clang, and the Intel
compiler. In this environment, only GCC is available.
