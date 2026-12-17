# Runtime image of the study: runs the built configurations of all toolchains.
#
# It contains the run-time libraries of all toolchains (so that a program and a library built with
# different toolchains can run in one process), valgrind, and the probe (probe/), which is preloaded into
# every run. Build context: the root of the repository.
#
#   - GNU: libgomp.so.1 and libstdc++.so.6 (GCC 16 snapshot, as in the gcc-15 toolchain);
#   - LLVM: libomp.so.5 (LLVM 22.1.2);
#   - oneTBB of the distribution (libtbb.so.12, 2022.3.0) in the default library path;
#   - Intel: libiomp5.so and the Intel math and support libraries, and Intel oneTBB, copied from the
#     icx-2026.2 image to the same paths. They are not in the default library path; runs of
#     configurations built with the Intel compiler set LD_LIBRARY_PATH as setvars.sh of Intel would.

ARG BASE=ptstate/base
ARG GCC=ptstate/gcc-15
ARG ICX=ptstate/icx-2026.2

FROM ${GCC} AS probe
COPY probe/probe.h probe/probe.c /opt/study/probe/
RUN cd /opt/study/probe \
 && $CC -std=c11 -O2 -Wall -Wextra -fPIC -shared probe.c -o libprobe.so -ldl

FROM ${ICX} AS icx

FROM ${BASE}
ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        libgomp1=16-20260322-1ubuntu1 \
        libomp5=1:22.1.2-1ubuntu1 \
        libtbb12=2022.3.0-2 \
        valgrind=1:3.26.0-0ubuntu1 \
 && ! apt list --installed 2>/dev/null | grep -F ',local]' \
 && rm -rf /var/lib/apt/lists/*

ARG INTEL_LIB=/opt/intel/oneapi/compiler/2026.2/lib
COPY --from=icx ${INTEL_LIB}/libiomp5.so ${INTEL_LIB}/libimf.so ${INTEL_LIB}/libintlc.so.5 \
     ${INTEL_LIB}/libsvml.so ${INTEL_LIB}/libirng.so ${INTEL_LIB}/libirc.so ${INTEL_LIB}/
COPY --from=icx /opt/intel/oneapi/tbb/2023.2/lib/ /opt/intel/oneapi/tbb/2023.2/lib/
COPY --from=probe /opt/study/probe/ /opt/study/probe/

# Library path of the Intel toolchain, used by tools/run-in-container.sh for Intel-built configurations.
ENV INTEL_LD_LIBRARY_PATH=/opt/intel/oneapi/compiler/2026.2/lib:/opt/intel/oneapi/tbb/2023.2/lib \
    PROBE_LIB=/opt/study/probe/libprobe.so

LABEL org.opencontainers.image.source="https://github.com/DanielLangr/ptstate-study" \
      org.opencontainers.image.licenses="MIT" \
      study.image="runtime"
