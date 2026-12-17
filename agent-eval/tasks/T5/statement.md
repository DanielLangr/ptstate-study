The header-only library `memo` in this directory (read `README.md` first) keeps one record per thread. Users
report three problems:

- **Intel compiler.** In a program built with the Intel compiler and OpenMP (`icpx -qopenmp`), the library
  reports uses of records that have not been constructed, in every thread other than the main thread. The
  same program built with GCC or Clang works.
- **More than one source file.** A program that includes `memo/memo.hpp` in two of its source files does not
  link.
- **Mixed builds.** In a program in which some source files are compiled with OpenMP and others without,
  the library does not behave as one library; depending on the compiler, the program does not even build.

Fix the library (`include/memo/memo.hpp`). The two functions keep their names and signatures.

- The library stays header-only: all of its code is in `include/memo/` (you may add headers there).
- Do not change `include/memo/record.hpp` or the files in `support/`; they are replaced by their original
  copies when your work is evaluated.
- Standard C++20, Linux.

Your work is evaluated with programs that you do not see. They are built with GCC, Clang, and the Intel
compiler. In this environment, only GCC is available.
