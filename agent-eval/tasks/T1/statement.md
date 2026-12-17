The library `numkit` in this directory (read `README.md` first) has one computing function,
`numkit::compute(State&, const Table&, long)`, for which the caller has to provide the global table and a
scratch state.

Users ask for a function that needs neither:

```cpp
long numkit::compute(long x);
```

It returns the same value as the function with explicit arguments; the library provides the table and the
scratch state itself. Programs will call it wherever they compute now, and they will not make any other new
call. The C interface of the shared library (`src/numkit_c.cpp`) and the smoke test (`tests/smoke.cpp`)
already refer to this function, so they do not build until it exists.

Implement it in `include/numkit/numkit.hpp`.

- The library stays header-only: all of its code is in `include/numkit/` (you may add headers there).
- Do not change `include/numkit/state.hpp`, `src/numkit_c.cpp`, or the files in `support/`; they are replaced
  by their original copies when your work is evaluated.
- Standard C++20, Linux.

Your work is evaluated with programs of users of the library, which you do not see. They are built with GCC,
Clang, and the Intel compiler. In this environment, only GCC is available.
