# Toolchain: GCC 15 with its OpenMP runtime (libgomp) and C++ standard library (libstdc++).
#
# Note: the distribution ships one set of GCC runtime libraries for all GCC versions. The shared
# libraries used at run time (libgomp.so.1, libstdc++.so.6) are therefore those of the newest
# GCC in the distribution (see the libgomp1 version below), not those of GCC 15.

ARG BASE=ptstate/base
FROM ${BASE}

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        g++-15=15.2.0-16ubuntu1 \
        gcc-15=15.2.0-16ubuntu1 \
        libgomp1=16-20260322-1ubuntu1 \
        libtbb-dev=2022.3.0-2 \
        make=4.4.1-3 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

# Every toolchain image names its compilers in CC and CXX and its OpenMP option in OPENMP_FLAGS.
ENV CC=gcc-15 \
    CXX=g++-15 \
    OPENMP_FLAGS=-fopenmp

LABEL study.toolchain="gcc-15"
