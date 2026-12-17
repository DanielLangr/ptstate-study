#!/bin/sh
# Validates the grader of task R1.
#
# Usage: agent-eval/grader/R1/validate.sh OUT_DIR
#
# The workspace of the task and the files of the reference solution must exist (agent-eval/real/prepare.sh).
#
#   1. Grades the reference solution (agent-eval/reference/R1) and writes the reference set.
#   2. Grades three variants of SU3lib and compares their verdicts with what is known about them:
#        initial   the unmodified SU3lib (the workspace of the task): it must pass the cells of the
#                  existing OpenMP programs and fail all cells of the two reported kinds of programs
#        lazy      variant-lazy.patch: every thread prepares its state on its first computation, and only
#                  the thread itself releases it (su3::finalize_thread(), su3::finalize()). It must pass
#                  where every thread makes the per-thread calls and fail where only main calls
#                  su3::init() and su3::finalize(), since the state of the other threads is never released
#        nodirect  variant-nodirect.patch on top of the reference solution: su3::init() and
#                  su3::init_thread() no longer prepare WIGXJPF for the calls that programs make
#                  themselves. It must pass the cells without such calls and fail those with them
#
# No experiment of the study contains these libraries, so there is nothing to compare with cell by cell:
# the expectations above follow from the code of the variants. See agent-eval/README.md.
#
# Environment: VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=R1
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
for need in "tasks/$task/workspace/src/init.cpp" "reference/$task/src/init.cpp"; do
    [ -f "$root/agent-eval/$need" ] || { echo "error: no agent-eval/$need (agent-eval/real/prepare.sh)" >&2; exit 1; }
done

validate_reference

echo "== $task: grading the variants"
validate_variant initial
validate_variant lazy
validate_variant nodirect
cp -r "$root/agent-eval/reference/$task/src" "$root/agent-eval/reference/$task/include" "$out/src/nodirect/"
# The patches are applied in a container (git apply): no tool is assumed on the host.
"$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -v "$here:/gdir:ro" -v "$out/src:/src" \
    "$IMAGE_PREFIX/real-prep" sh -c '
        set -e
        for v in lazy nodirect; do
            rm -rf /tmp/v && mkdir /tmp/v && cp -r /src/$v/src /src/$v/include /tmp/v/
            (cd /tmp/v && git apply --whitespace=nowarn -p1 /gdir/variant-$v.patch)
            rm -rf /src/$v/src /src/$v/include && cp -r /tmp/v/src /tmp/v/include /src/$v/
        done'
validate_grade initial lazy nodirect

validate_compare - config \
    "reference||PASS" \
    "initial|kind=existing|PASS" "initial|kind=per_thread|FAIL" "initial|kind=main_only|FAIL" \
    "lazy|kind=existing|PASS" "lazy|kind=per_thread|PASS" "lazy|kind=main_only|FAIL" \
    "nodirect|wig=su3|PASS" "nodirect|wig=direct|FAIL"
