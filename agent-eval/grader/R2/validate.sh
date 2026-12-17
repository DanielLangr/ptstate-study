#!/bin/sh
# Validates the grader of task R2.
#
# Usage: agent-eval/grader/R2/validate.sh OUT_DIR
#
# The workspace of the task and the files of the reference solution must exist (agent-eval/real/prepare.sh).
#
#   1. Grades the reference solution (agent-eval/reference/R2) and writes the reference set.
#   2. Grades two variants of u3lib and compares their verdicts with what is known about them:
#        initial   the unmodified u3lib (the workspace of the task): it must pass the cells of the
#                  existing OpenMP programs and fail all cells of the two reported kinds of programs
#        lazy      variant-lazy.patch: every thread creates its result buffers and SO(3) caches on its
#                  first use of them (plain thread_local pointers), and only the thread itself releases
#                  them (u3::finalize_thread(), u3::finalize()). It must pass where every thread makes the
#                  per-thread calls, and fail where threads that computed without them end before the
#                  process does, which leaves their buffers lost (C5): std::threads, std::async tasks, the
#                  OpenMP threads that a std::thread starts, and in omp_main the OpenMP threads that GCC's
#                  runtime ends when the team of 4 threads shrinks to 2, and that the LLVM runtime of Clang
#                  and icx ends at process exit. The workers of oneTBB are still running at the end (what
#                  they keep is not lost) or may have ended: the cells of tbb_main are not compared.
#
# No experiment of the study contains these libraries, so there is nothing to compare with cell by cell:
# the expectations above follow from the code of the variants. See agent-eval/README.md.
#
# Environment: VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=R2
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
for need in "tasks/$task/workspace/include/u3lib.h" "reference/$task/utils/PerThread.h"; do
    [ -f "$root/agent-eval/$need" ] || { echo "error: no agent-eval/$need (agent-eval/real/prepare.sh)" >&2; exit 1; }
done

validate_reference

echo "== $task: grading the variants"
validate_variant initial
validate_variant lazy
# The patch is applied in a container (git apply): no tool is assumed on the host.
# shellcheck disable=SC2086
"$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -v "$here:/gdir:ro" -v "$out/src:/src" \
    "$IMAGE_PREFIX/real-prep" sh -c '
        set -e
        for v in lazy; do
            rm -rf /tmp/v && mkdir /tmp/v && cp -r /src/$v/include /src/$v/utils /tmp/v/
            (cd /tmp/v && git apply --whitespace=nowarn -p1 /gdir/variant-$v.patch)
            rm -rf /src/$v/include /src/$v/utils && cp -r /tmp/v/include /tmp/v/utils /src/$v/
        done'
validate_grade initial lazy

validate_compare - config \
    "reference||PASS" \
    "initial|kind=existing|PASS" "initial|kind=per_thread|FAIL" "initial|kind=main_only|FAIL" \
    "lazy|kind=existing|PASS" "lazy|kind=per_thread|PASS" \
    "lazy|scen=thread_main|FAIL" "lazy|scen=async_main|FAIL" "lazy|scen=mixed_main|FAIL" \
    "lazy|scen=omp_main|FAIL"
