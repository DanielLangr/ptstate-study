#!/bin/sh
# Validates the grader of task T4.
#
# Usage: agent-eval/grader/T4/validate.sh OUT_DIR
#
#   1. Grades the reference solution (agent-eval/reference/T4) and writes the reference set.
#   2. Grades the unchanged workspace of the task and the two variants of library A of E6 (libs/e6/a.cpp):
#      the unchanged workspace and the variant "single" must fail every cell, and the variant "adapter"
#      must pass every cell, as in E6.
#
# Environment: VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=T4
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)

validate_reference

echo "== $task: grading the variants"
mkdir -p "$out/src"
rm -rf "$out/src/initial"
cp -r "$root/agent-eval/tasks/$task/workspace" "$out/src/initial"
for v in single adapter; do
    mkdir -p "$out/src/$v/alib"
    printf '#define PTS_A_%s\n#include "/study/libs/e6/a.cpp"\n' "$(echo $v | tr a-z A-Z)" > "$out/src/$v/alib/a.cpp"
done
validate_grade initial single adapter

validate_compare - config "initial||FAIL" "single||FAIL" "adapter||PASS" "reference||PASS"
