# Toolchain: Clang 22 with the LLVM OpenMP runtime (libomp) and the GNU C++ standard library
# (libstdc++).
#
# Notes:
#   - Clang uses the C++ standard library of GCC (the headers of GCC 15, as the gcc-15 toolchain),
#     so that code built with both toolchains can be combined in one process.
#   - The distribution ships one LLVM OpenMP runtime (package libomp5) for all Clang versions;
#     it is that of LLVM 22, the same version as this compiler.
#   - The GNU OpenMP runtime (libgomp1) is installed as well, as a dependency of the compiler
#     packages; code built with this toolchain does not use it.

ARG BASE=ptstate/base
FROM ${BASE}

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        clang-22=1:22.1.2-1ubuntu1 \
        libomp-22-dev=1:22.1.2-1ubuntu1 \
        libomp5=1:22.1.2-1ubuntu1 \
        libstdc++-15-dev=15.2.0-16ubuntu1 \
        libtbb-dev=2022.3.0-2 \
        make=4.4.1-3 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

# Every toolchain image names its compilers in CC and CXX and its OpenMP option in OPENMP_FLAGS.
ENV CC=clang-22 \
    CXX=clang++-22 \
    OPENMP_FLAGS=-fopenmp

LABEL study.toolchain="clang-22"
