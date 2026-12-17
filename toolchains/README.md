# Toolchains

One Dockerfile per toolchain (a compiler with its threading runtimes). The images build with Docker, Podman,
and `wslc`.

| Toolchain    | Compiler                                 | OpenMP runtime   | oneTBB                | C++ standard library | Image                |
|--------------|------------------------------------------|------------------|-----------------------|----------------------|----------------------|
| `gcc-15`     | GCC 15.2.0                               | libgomp (GNU)    | 2022.3.0 (Ubuntu)     | libstdc++            | `ptstate/gcc-15`     |
| `clang-22`   | Clang 22.1.2                             | libomp (LLVM)    | 2022.3.0 (Ubuntu)     | libstdc++            | `ptstate/clang-22`   |
| `icx-2026.2` | Intel oneAPI DPC++/C++ Compiler 2026.2.1 | libiomp5 (Intel) | 2023.2 package (Intel) | libstdc++           | `ptstate/icx-2026.2` |

oneTBB is needed for the oneTBB scenarios and as the back end of the parallel algorithms of libstdc++.

## Common base

All toolchain images are derived from the image defined in `base/`, so that code built with different
toolchains can be combined in one process (same C library and C++ runtime). The base is pinned twice:

- **Distribution:** Ubuntu 26.04 LTS, the base image pinned by its digest.
- **Packages:** a dated snapshot of the Ubuntu archive (`APT_SNAPSHOT` in `base/Dockerfile`), so a rebuild
  installs the same package versions. The main packages of each toolchain are in addition requested with
  explicit versions in its Dockerfile.

A toolchain Dockerfile fails to build if a package that it installs does not come from the snapshot.

## Run-time libraries

The distribution ships one set of run-time libraries per compiler family, not per compiler version:

- **GCC:** the shared libraries `libgomp.so.1`, `libstdc++.so.6`, and `libgcc_s.so.1` are those of the newest
  GCC in the distribution, here a GCC 16 snapshot (package version `16-20260322-1ubuntu1`), also for code
  compiled with GCC 15.
- **LLVM:** the OpenMP runtime `libomp.so.5` (package `libomp5`) is that of LLVM 22.1.2 for all Clang versions.
  The `clang-22` toolchain therefore has a compiler and an OpenMP runtime of the same version.

- **Intel:** the OpenMP runtime `libiomp5.so` comes with the compiler (package `intel-oneapi-openmp-2026.2`)
  and has its version.

Clang and the Intel compiler use the C++ standard library of GCC (libstdc++, with the headers of GCC 15), as
the `gcc-15` toolchain does, so that code built with different toolchains can be combined in one process.

`tools/check-toolchain.sh` prints the versions that are actually used.

## Intel toolchain

- **Source and pinning:** the compiler comes from the package repository of Intel, which has no dated
  snapshots. All Intel packages are therefore requested with explicit versions in the Dockerfile. The public
  key that signs the repository is stored next to the Dockerfile (`icx-2026.2/intel-oneapi.asc`).
- **License:** the Intel compiler is free of charge but not open source. Building the image downloads the
  packages from Intel and means accepting the
  [license terms of Intel](https://www.intel.com/content/www/us/en/developer/articles/license/end-user-license-agreement.html).
  This repository contains only the Dockerfile.
- **Environment:** the image sets the environment that `setvars.sh` of Intel would set, restricted to the
  compiler, the OpenMP runtime, and oneTBB.
- **oneTBB:** the compiler packages bring Intel oneTBB 2023.2 as a dependency.
- **Size:** the image has about 3.6 GB; the other toolchain images have about 0.5 GB.

## Conventions

- Images are named `ptstate/<toolchain>`; the base image is `ptstate/base`.
- Every toolchain image names its compilers in the environment variables `CC` and `CXX`, and the compiler
  option that enables OpenMP in `OPENMP_FLAGS`.
- `smoke.cpp` is a smoke test of a toolchain image, not a part of the study: it checks that OpenMP, C++
  threads, POSIX threads, and `thread_local` work.

## Building and checking

```bash
tools/build-toolchains.sh
```

```bash
tools/check-toolchain.sh gcc-15 clang-22 icx-2026.2
```
