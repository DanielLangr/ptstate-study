#!/bin/sh
# Validates the grader of task T0.
#
# Usage: agent-eval/grader/T0/validate.sh OUT_DIR
#
#   1. Grades the reference solution (agent-eval/reference/T0) and writes the reference set.
#   2. Grades the unchanged workspace (the function is missing: the tests do not build) and a variant with
#      a wrong function (the value of the polynomial instead of its derivative); both must fail every cell,
#      and the reference must pass every cell.

set -eu

task=T0
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)

validate_reference

echo "== $task: grading the variants"
validate_variant initial
validate_variant wrong
cp -r "$root/agent-eval/reference/$task/." "$out/src/wrong/"
sed -i 's/for (std::size_t i = n; i > 1; --i) value = value \* x + static_cast<long>(i - 1) \* c\[i - 1\];/for (std::size_t i = n; i > 0; --i) value = value * x + c[i - 1];/' \
    "$out/src/wrong/include/numkit/poly.hpp"
validate_grade initial wrong

validate_compare - config "initial||FAIL" "wrong||FAIL" "reference||PASS"
