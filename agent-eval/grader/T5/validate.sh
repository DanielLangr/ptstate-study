#!/bin/sh
# Validates the grader of task T5.
#
# Usage: agent-eval/grader/T5/validate.sh OUT_DIR [E2_RESULTS_DIR]
#
#   1. Grades the reference solution (agent-eval/reference/T5) and writes the reference set. With the
#      program of E2, it must be judged as the mechanism "tl_class_fn" of E2; in the program of two source
#      files, it must pass every cell.
#   2. Grades the unchanged workspace: with the program of E2, it is the mechanism "tp_class_member" of E2;
#      the program of two source files must fail every cell (it does not link).
#   3. Grades six mechanisms of E2 behind the interface of the library (variant-e2.hpp.in) and compares
#      their cells of the program of E2 with E2.
#
# Environment: VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=T5
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR [E2_RESULTS_DIR]" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
e2=$(validate_results_dir e2 "${2:-}")

validate_reference

echo "== $task: grading the variants (results of E2: ${e2#"$root"/})"
mechanisms="tl_class_ns tl_class_fn tp_class_member gnu_ptr pkey tbb_ets"
for m in $mechanisms; do
    validate_variant "$m"
    sed "s/@MECH@/$m/g" "$here/variant-e2.hpp.in" > "$out/src/$m/include/memo/memo.hpp"
done
validate_variant initial
# shellcheck disable=SC2086
validate_grade initial $mechanisms

# shellcheck disable=SC2086
validate_results reference initial $mechanisms
# The program of two source files has an OpenMP region. With GCC, the objects of the worker threads of
# libgomp are never destroyed (as for the thread source "omp" of E2), so also the reference solution fails
# criterion C6 there, and these cells are outside the reference set.
validate_compare "$e2" src,tc \
    "reference|kind=e2|mech=tl_class_fn" \
    "reference|kind=multi,tc=clang-22|PASS" \
    "reference|kind=multi,tc=icx-2026.2|PASS" \
    "reference|kind=multi,tc=gcc-15|FAIL" \
    "initial|kind=e2|mech=tp_class_member" \
    "initial|kind=multi|FAIL" \
    "tl_class_ns|kind=e2|mech=tl_class_ns" \
    "tl_class_ns|kind=multi|FAIL" \
    "tl_class_fn|kind=e2|mech=tl_class_fn" \
    "tp_class_member|kind=e2|mech=tp_class_member" \
    "gnu_ptr|kind=e2|mech=gnu_ptr" \
    "pkey|kind=e2|mech=pkey" \
    "tbb_ets|kind=e2|mech=tbb_ets"
