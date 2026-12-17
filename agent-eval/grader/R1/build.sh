#!/bin/sh
# Builds SU3lib from a submission and the grading program with the toolchain of the image in which it runs
# (called by the build scripts of matrix.yaml).
#
# Usage: build.sh TOOLCHAIN BUILD_DIR PROBE_OPTIONS...
#
# SU3lib is built from /submission/src/*.cpp with the headers in /submission/include, as a static library,
# with the options of the config.mk of the task (C++20, -O3, NDEBUG, DTU3R3_CACHE, the 80-bit long double,
# OpenMP), plus -g. WIGXJPF (the prebuilt library of the workspace) and the Boost headers are those of
# agent-eval/real/deps. The program (main.cpp) is linked with the library, WIGXJPF, and the observers of
# WIGXJPF (wigwrap.cpp, -Wl,--wrap).
#
# Everything is compiled in the file system of the container: compiling against headers in a mounted
# directory is several times slower. The source files are compiled R1_BUILD_JOBS at a time (default 4).

set -eu

tc=$1
B=$2
shift 2
deps=/study/agent-eval/real/deps
gdir=/study/agent-eval/grader/R1
w=/tmp/r1-build
rm -rf "$w"
mkdir -p "$w/obj" "$w/deps" "$B/lib" "$B/bin"
tar -C "$w/deps" -xzf "$deps/headers.tar.gz"
cp -r /submission/src /submission/include "$w/"
cp -r "$deps/wigxjpf-1.13/inc" "$w/deps/wigxjpf"
cp "$gdir/main.cpp" "$gdir/wigwrap.cpp" "$gdir/workload.h" "$gdir/expected.h" /study/probe/probe.h "$w/"

# deps/compat (quadmath.h of GCC) is searched last: GCC finds its own header first.
INC="-I$w/include -I$w/deps/wigxjpf -I$w/deps/include -idirafter $w/deps/compat"
FLAGS="-std=c++20 -O3 -g -DNDEBUG -DDTU3R3_CACHE -DHAVE_80BIT_LONG_DOUBLE $OPENMP_FLAGS $INC"
export FLAGS w

# shellcheck disable=SC2016
ls "$w"/src/*.cpp | xargs -P "${R1_BUILD_JOBS:-4}" -I{} \
    sh -c '$CXX $FLAGS -c "$1" -o "$w/obj/$(basename "$1" .cpp).o"' sh {}
ar rcs "$B/lib/libSU3-$tc.a" "$w"/obj/*.o

# The options of the probe without its include directory in the mounted study (probe.h was copied).
probe=""
for opt in "$@"; do
    case "$opt" in
        -I/study/*) ;;
        *) probe="$probe $opt" ;;
    esac
done
# shellcheck disable=SC2086
$CXX -std=c++20 -O2 -g -pthread $OPENMP_FLAGS $INC "$w/main.cpp" "$w/wigwrap.cpp" \
    "$B/lib/libSU3-$tc.a" "$deps/wigxjpf-1.13/lib/libwigxjpf.a" \
    -Wl,--wrap=wigxjpf_fill_factors,--wrap=wigxjpf_temp_alloc,--wrap=wigxjpf_temp_free \
    -Wl,--wrap=calc_3j_double,--wrap=calc_6j_double,--wrap=calc_9j_double \
    -Wl,--wrap=calc_3j_long_double,--wrap=calc_6j_long_double,--wrap=calc_9j_long_double \
    -ltbb -o "$B/bin/prog-$tc" $probe
