#!/bin/sh
# Writes expected.h: the values that the grading program of task R1 expects (workload.h), computed with
# the unmodified SU3lib of agent-eval/real/deps in one thread, with the GCC toolchain of the study.
#
# Usage: agent-eval/grader/R1/make-expected.sh
#
# To be run again only if workload.h changes; expected.h is committed.

set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"

# shellcheck disable=SC2086
"$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -v "$root:/study:ro" -v "$here:/gdir" \
    "$IMAGE_PREFIX/gcc-15" sh -c '
        set -eu
        deps=/study/agent-eval/real/deps
        w=/tmp/expected
        mkdir -p "$w/deps"
        tar -C "$w/deps" -xzf "$deps/headers.tar.gz"
        cp -r "$deps/su3lib/src" "$deps/su3lib/include" "$w/"
        cp -r "$deps/wigxjpf-1.13/inc" "$w/deps/wigxjpf"
        cp /gdir/gen-expected.cpp /gdir/workload.h "$w/"
        cd "$w"
        FLAGS="-std=c++20 -O3 -DNDEBUG -DDTU3R3_CACHE -DHAVE_80BIT_LONG_DOUBLE $OPENMP_FLAGS -Iinclude -Ideps/wigxjpf -Ideps/include"
        export FLAGS
        ls src/*.cpp | xargs -P 4 -I{} sh -c "\$CXX \$FLAGS -c {} -o \$(basename {} .cpp).o"
        $CXX $FLAGS gen-expected.cpp ./*.o "$deps/wigxjpf-1.13/lib/libwigxjpf.a" -o gen-expected
        ./gen-expected > expected.h
        cp expected.h /gdir/expected.h
        head -n 1 expected.h'
