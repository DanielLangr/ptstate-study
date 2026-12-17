#!/bin/sh
# Writes expected.h: the values that the grading program of task R2 expects (workload.h), computed with
# the unmodified u3lib of agent-eval/real/deps in one thread, with the GCC toolchain of the study and the
# options of the grading (build.sh).
#
# Usage: agent-eval/grader/R2/make-expected.sh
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
        wj=$deps/libwignernj-0.7.0
        w=/tmp/expected
        mkdir -p "$w/deps"
        tar -C "$w/deps" -xzf "$deps/headers.tar.gz"
        cp -r "$deps/eigen-3.4.0/Eigen" "$w/deps/include/"
        cp -r "$deps/u3lib/include" "$deps/u3lib/utils" "$w/"
        cp /gdir/gen-expected.cpp /gdir/workload.h "$w/"
        cd "$w"
        $CXX -std=c++20 -O3 -DUSE_OPENMP -DUSE_WIGNERNJ $OPENMP_FLAGS -Iinclude -Iinclude/internal -Iutils \
            -Ideps/include -I"$wj/include" gen-expected.cpp -L"$wj/lib" -Wl,-rpath,"$wj/lib" -lwignernj \
            -o gen-expected
        ./gen-expected > expected.h
        cp expected.h /gdir/expected.h
        head -n 1 expected.h'
