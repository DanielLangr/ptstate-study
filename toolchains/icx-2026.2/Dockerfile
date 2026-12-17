# Toolchain: Intel oneAPI DPC++/C++ Compiler 2026.2 (icx, icpx) with the Intel OpenMP runtime
# (libiomp5) and the GNU C++ standard library (libstdc++).
#
# Notes:
#   - The compiler comes from the package repository of Intel, which has no dated snapshots.
#     All Intel packages are therefore requested with explicit versions.
#   - The compiler uses the C++ standard library of GCC (the headers of GCC 15, as the other
#     toolchains), so that code built with different toolchains can be combined in one process.
#   - The compiler packages bring Intel oneTBB as a dependency.
#   - Installing the packages means accepting the license terms of Intel:
#     https://www.intel.com/content/www/us/en/developer/articles/license/end-user-license-agreement.html

ARG BASE=ptstate/base
FROM ${BASE}

ARG DEBIAN_FRONTEND=noninteractive

# Public key that signs the package repository of Intel, from
# https://apt.repos.intel.com/intel-gpg-keys/GPG-PUB-KEY-INTEL-SW-PRODUCTS.PUB
COPY intel-oneapi.asc /usr/share/keyrings/intel-oneapi.asc

RUN printf '%s\n' \
        'Types: deb' \
        'URIs: https://apt.repos.intel.com/oneapi' \
        'Suites: all' \
        'Components: main' \
        'Signed-By: /usr/share/keyrings/intel-oneapi.asc' \
        > /etc/apt/sources.list.d/intel-oneapi.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
        intel-oneapi-compiler-dpcpp-cpp-2026.2=2026.2.1-990 \
        intel-oneapi-dpcpp-cpp-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-dpcpp-cpp-common-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-dpcpp-cpp-runtime-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-shared-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-shared-common-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-shared-runtime-2026.2=2026.2.1-990 \
        intel-oneapi-openmp-2026.2=2026.2.1-990 \
        intel-oneapi-openmp-common-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-cpp-eclipse-cfg-2026.2=2026.2.1-990 \
        intel-oneapi-compiler-dpcpp-eclipse-cfg-2026.2=2026.2.1-990 \
        intel-oneapi-icc-eclipse-plugin-cpp-2026.2=2026.2.1-990 \
        intel-oneapi-dev-utilities-2026.2=2026.2.1-32 \
        intel-oneapi-dev-utilities-eclipse-cfg-2026.2=2026.2.1-32 \
        intel-oneapi-dpcpp-debugger-2026.2=2026.2.0-138 \
        intel-oneapi-libdpstd-devel-2022.14=2022.14.0-154 \
        intel-oneapi-tbb-2023.2=2023.2.0-492 \
        intel-oneapi-tbb-devel-2023.2=2023.2.0-492 \
        intel-oneapi-tcm-1.6=1.6.0-178 \
        intel-oneapi-umf-1.2=1.2.0-116 \
        intel-oneapi-common-licensing-2026.2=2026.2.0-35 \
        intel-oneapi-common-oneapi-vars-2026.2=2026.2.0-35 \
        intel-oneapi-common-vars=2026.2.0-35 \
        g++=4:15.2.0-5ubuntu1 \
        g++-15=15.2.0-16ubuntu1 \
        make=4.4.1-3 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

# The environment that /opt/intel/oneapi/setvars.sh would set, restricted to the compiler, the
# OpenMP runtime, and oneTBB. It is set here because a build stage derived from this image
# cannot source that script for every command.
ENV ONEAPI_ROOT=/opt/intel/oneapi \
    CMPLR_ROOT=/opt/intel/oneapi/compiler/2026.2 \
    TBBROOT=/opt/intel/oneapi/tbb/2023.2 \
    PATH=/opt/intel/oneapi/compiler/2026.2/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LD_LIBRARY_PATH=/opt/intel/oneapi/compiler/2026.2/lib:/opt/intel/oneapi/tbb/2023.2/lib:/opt/intel/oneapi/umf/1.2/lib:/opt/intel/oneapi/tcm/1.6/lib \
    LIBRARY_PATH=/opt/intel/oneapi/compiler/2026.2/lib:/opt/intel/oneapi/tbb/2023.2/lib:/opt/intel/oneapi/umf/1.2/lib:/opt/intel/oneapi/tcm/1.6/lib \
    C_INCLUDE_PATH=/opt/intel/oneapi/tbb/2023.2/include \
    CPLUS_INCLUDE_PATH=/opt/intel/oneapi/tbb/2023.2/include \
    CMAKE_PREFIX_PATH=/opt/intel/oneapi/tbb/2023.2:/opt/intel/oneapi/compiler/2026.2

# Every toolchain image names its compilers in CC and CXX and its OpenMP option in OPENMP_FLAGS.
ENV CC=icx \
    CXX=icpx \
    OPENMP_FLAGS=-qopenmp

LABEL study.toolchain="icx-2026.2"
