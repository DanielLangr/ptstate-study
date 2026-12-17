#!/bin/sh
# Builds the grading program of task R2 with u3lib from a submission, with the toolchain of the image in
# which it runs (called by the build scripts of matrix.yaml).
#
# Usage: build.sh TOOLCHAIN BUILD_DIR PROBE_OPTIONS...
#
# u3lib is header-only: the program (main.cpp) is compiled with the headers in /submission/include and
# /submission/utils, with the options of u3lib's own configuration (config/config.generated.mk of the
# workspace: C++20, -O3, assertions enabled, USE_OPENMP, USE_WIGNERNJ, OpenMP), plus -g. Eigen, the Boost
# headers, and libwignernj (a shared library, as u3lib's configuration builds it) are those of
# agent-eval/real/deps. libwignernj stays outside the build directory: the leak check of the valgrind run
# (C5) counts the blocks allocated by the program and by u3lib, not those of libwignernj itself.
#
# Everything is compiled in the file system of the container: compiling against headers in a mounted
# directory is several times slower.

set -eu

tc=$1
B=$2
shift 2
deps=/study/agent-eval/real/deps
wj=$deps/libwignernj-0.7.0
gdir=/study/agent-eval/grader/R2
w=/tmp/r2-build
rm -rf "$w"
mkdir -p "$w/deps" "$B/bin"
tar -C "$w/deps" -xzf "$deps/headers.tar.gz"
cp -r "$deps/eigen-3.4.0/Eigen" "$w/deps/include/"
cp -r "$wj/include" "$w/deps/wignernj"
cp -r /submission/include /submission/utils "$w/"
cp "$gdir/main.cpp" "$gdir/workload.h" "$gdir/expected.h" /study/probe/probe.h "$w/"

# The options of the probe without its include directory in the mounted study (probe.h was copied).
probe=""
for opt in "$@"; do
    case "$opt" in
        -I/study/*) ;;
        *) probe="$probe $opt" ;;
    esac
done
# shellcheck disable=SC2086
$CXX -std=c++20 -O3 -g -DUSE_OPENMP -DUSE_WIGNERNJ $OPENMP_FLAGS -pthread \
    -I"$w/include" -I"$w/include/internal" -I"$w/utils" -I"$w/deps/include" -I"$w/deps/wignernj" \
    "$w/main.cpp" -L"$wj/lib" -Wl,-rpath,"$wj/lib" -lwignernj -ltbb -o "$B/bin/prog-$tc" $probe
