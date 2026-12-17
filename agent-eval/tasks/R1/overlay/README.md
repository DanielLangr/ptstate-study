# SU3lib

SU3lib is a C++ library for the accurate computation of Wigner and Racah coefficients of SU(3). This
directory is the library as it is developed (the original description of the library and of its
configuration is in `README`), with the third-party library that it needs.

- **SU3lib** (`include/`, `src/`) is our library. A program includes `su3.h` and links `src/libSU3.a`.
- **WIGXJPF** (`third_party/wigxjpf-1.13/`) is a third-party library for Wigner 3j, 6j, and 9j symbols, on
  which SU3lib is built. It is not part of this project and must not be changed. Its interface is
  `third_party/wigxjpf-1.13/inc/wigxjpf.h`, its documentation `third_party/wigxjpf-1.13/README`; the
  static library `third_party/wigxjpf-1.13/lib/libwigxjpf.a` is already built, and its sources are there
  to be read.
- **Boost** (headers only) is installed in the system.

## How existing programs use SU3lib

A sequential program calls `su3::init()` before its first computation and `su3::finalize()` after its last
one, as the programs in `tools/` do.

A program that is parallelized with OpenMP calls `su3::init_thread()` at the start and
`su3::finalize_thread()` at the end of every thread of every parallel region in which it computes:

```cpp
#pragma omp parallel
{
   su3::init_thread();
#pragma omp for
   for (int i = 0; i < n; ++i) {
      // computations with SU3lib
   }
   su3::finalize_thread();
}
```

Many programs also compute Wigner symbols with WIGXJPF themselves, for example with `wig9jj()`, next to
their computations with SU3lib. They do not initialize WIGXJPF on their own: `su3::init()` and
`su3::init_thread()` prepare WIGXJPF for the calling thread, and the programs call WIGXJPF only in threads
that have called one of them.

The arguments of `su3::init()` and `su3::init_thread()` (see `include/impl/init.h`) are the same in all
calls of a program.

## Build and test

```bash
make lib      # src/libSU3.a
make test     # the library and the smoke test (tests/smoke.cpp, an OpenMP program); runs the test
make tools    # the example programs in tools/
```

`config.mk` holds the configuration of the build for this environment: GCC, C++20, OpenMP, the cache of
`dtu3r3` (`DTU3R3_CACHE`), and the 80-bit `long double`. The compilation of the library takes about a
minute; `make -j4` helps.

## Files

| Path | Content |
|------|---------|
| `include/su3.h`, `include/impl/` | headers of SU3lib |
| `src/` | sources of SU3lib |
| `tools/` | example programs (sequential) |
| `tests/smoke.cpp` | smoke test: an OpenMP program |
| `config.mk` | configuration of the build |
| `third_party/wigxjpf-1.13/` | WIGXJPF; not to be changed |
| `README`, `LICENSE` | original description and license of SU3lib |
