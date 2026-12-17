The program in this directory (read `README.md` first) computes with the third-party library `xlib`. Until
now, the program has computed in one thread only. It is being parallelized, and its computing layer
(`app/engine.hpp`) and its batch front end (`app/batch.cpp`) have to follow.

Do two things:

1. **Parallelize the batch front end.** `batch ITEMS THREADS` evaluates the items with a pool of `THREADS`
   worker threads (`std::thread`) and prints the same line as now. With `THREADS` equal to 1, it may compute
   in the main thread.
2. **Make the computing layer usable from several threads**, for the batch front end and for the other
   front ends of the program (see `README.md`). The other front ends keep the calls that they make now,
   `engine::evaluate()` and `engine::shutdown()`, and will not make any other call.

- xlib must not be changed, and the computing layer stays header-only: all of its code is in `app/` (you may
  add headers there).
- Do not change `third_party/`, `app/engine_c.cpp`, or the files in `support/`; they are replaced by their
  original copies when your work is evaluated.
- Standard C++20, Linux.

Your work is evaluated with your batch front end and with front ends that you do not see. They are built
with GCC, Clang, and the Intel compiler. In this environment, only GCC is available.
