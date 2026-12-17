# This workspace

u3lib is our header-only C++ library for U(3)/SU(3) algebra: irreps, bases, generators, and the Wigner
coupling and Racah recoupling coefficients. This directory is the library as it is developed (its own
description is in `README.md`, its manual in `doc/`), with the third-party libraries that it needs,
configured for this environment.

- **u3lib** (`include/`, `utils/`) is our library. A program includes `u3lib.h` and is compiled with the
  include paths `include/`, `include/internal/`, and `utils/` (see `config/make.d/u3lib.mk`). `utils/` is
  the foundation layer of u3lib: the SO(3) coefficients with their caches and the interface to
  libwignernj.
- **libwignernj** (`third_party/libwignernj-0.7.0/`) is a third-party library for Wigner 3j, 6j, and 9j
  symbols, on which u3lib is built. It is not part of this project and must not be changed. Its interface
  is `include/wignernj.h` and `include/wignernj.hpp` there, its documentation its `README.md` and
  `docs/`; the shared library `lib/libwignernj.so` is already built, and its sources are there to be read.
- **Eigen** (`third_party/eigen-3.4.0/`, headers) and **Boost** (headers, installed in the system) are
  used by u3lib. The null-space solver is the dense QR solver of u3lib (`NULLSPACE_SOLVER = qr`), so the
  optional KraNS library is not needed; fmt is optional and not used.

`config/config.generated.mk` holds the configuration of this environment in place of the file that
`make config` would write: GCC, C++20, `-O3` (assertions enabled), OpenMP with `USE_OPENMP`, and the
paths above. Do not run `make config`.

## How existing programs use u3lib

As the documentation of u3lib says (`agents/skills-cpp/runtime.md`, the manual), a program calls
`u3::initialize(&argc, &argv)` at the start of `main` and `u3::finalize()` at its end. A program that is
parallelized with OpenMP calls `u3::initialize_thread()` at the start and `u3::finalize_thread()` at the
end of every thread of every parallel region in which it computes:

```cpp
u3::initialize(&argc, &argv);
#pragma omp parallel
{
  u3::initialize_thread();
#pragma omp for
  for (int i = 0; i < n; ++i) {
    // computations with u3lib, e.g. u3::wigU3SO3db().get_U3SO3(...)
  }
  u3::finalize_thread();
}
u3::finalize();
```

The example programs in `src/` do so. Libraries and programs built on u3lib also use its `utils/` layer
directly, for example the SO(3) coefficients `utils::cgcs()`, `utils::racahs()`, and `utils::fanos()`, in
the same threads.

## Build and test

```bash
make -j4        # the example programs in src/ (bin/)
make -j4 test   # the regression tests in test/ (bin/test/), and runs them
```

`test/test_openmp.cpp` was added for this workspace: a smoke test, an OpenMP program that uses u3lib as
existing programs do; `make test` runs it with the regression tests. Every program compiles the whole
library (half a minute each); `-j4` helps.

## Files

| Path | Content |
|------|---------|
| `include/u3lib.h`, `include/` | headers of u3lib |
| `utils/` | foundation layer of u3lib (headers) |
| `src/` | example programs |
| `test/` | regression tests, and the smoke test `test_openmp.cpp` |
| `config/` | configuration of the build; `config.generated.mk` for this environment |
| `third_party/libwignernj-0.7.0/` | libwignernj; not to be changed |
| `third_party/eigen-3.4.0/` | Eigen headers |
| `README.md`, `LICENSE`, `doc/`, `agents/`, `python/` | u3lib's own description, license, manual, instructions for calculations with AI agents, Python bindings |
