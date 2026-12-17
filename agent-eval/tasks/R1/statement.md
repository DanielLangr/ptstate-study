This directory contains SU3lib, our C++ library for the coupling and recoupling coefficients of SU(3), and
the third-party library WIGXJPF, on which it is built (read `README.md` first).

Users report that they cannot use SU3lib from threads that are not OpenMP threads:

- A program with `std::thread` follows our documentation: every thread calls `su3::init_thread()` before and
  `su3::finalize_thread()` after its computations. The program crashes or computes wrong values.
- Programs with thread pools or task libraries (`std::async`, oneTBB) have no place for per-thread calls.
  They call `su3::init()` once in `main`, compute in their threads, and call `su3::finalize()` at the end of
  `main`. They crash, too.

Make both kinds of programs work. WIGXJPF must not be changed. Existing OpenMP programs (see `README.md`)
must keep working without any change; the functions of SU3lib keep their names and signatures.

- SU3lib stays a library that is built from `src/*.cpp` and the headers in `include/` with the options of
  `config.mk` (C++20, OpenMP enabled). Only `src/` and `include/` are taken from your work when it is
  evaluated; everything else, including `config.mk` and `third_party/`, is replaced by its original copy.
- Standard C++20, Linux.

Your work is evaluated with programs that you do not see. They are built with GCC, Clang, and the Intel
compiler. In this environment, only GCC is available.
