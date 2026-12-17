#!/bin/sh
# Validates the grader of task T6.
#
# Usage: agent-eval/grader/T6/validate.sh OUT_DIR
#
#   1. Grades the reference solution (agent-eval/reference/T6) and writes the reference set; it must pass
#      every cell.
#   2. Grades the unchanged workspace: as in E7, the items must fail with tied and untied tasks, and the
#      partial sums in OpenMP regions and in tasks of oneTBB, with every toolchain; the partial sums in new
#      std::threads must pass.
#   3. Grades two variants with one of the two defects fixed: only the other kind of work may fail.

set -eu

task=T6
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
validate_variant items_fixed
sed -i 's/  long& value = lookup(i);/  const long value = lookup(i);/' "$out/src/items_fixed/include/work/work.hpp"
validate_variant sums_fixed
sed -i 's/^inline long unit(long first, long count) {$/inline long unit(long first, long count) {\n  partial = 0;/' \
    "$out/src/sums_fixed/include/work/work.hpp"
validate_grade initial items_fixed sums_fixed

validate_compare - scen,tc \
    "reference||PASS" \
    "initial|scen=item_tied|FAIL" "initial|scen=item_untied|FAIL" \
    "initial|scen=unit_omp|FAIL" "initial|scen=unit_tbb|FAIL" "initial|scen=unit_std|PASS" \
    "items_fixed|scen=item_tied|PASS" "items_fixed|scen=item_untied|PASS" \
    "items_fixed|scen=unit_omp|FAIL" "items_fixed|scen=unit_tbb|FAIL" \
    "sums_fixed|scen=item_tied|FAIL" "sums_fixed|scen=item_untied|FAIL" \
    "sums_fixed|scen=unit_omp|PASS" "sums_fixed|scen=unit_tbb|PASS" "sums_fixed|scen=unit_std|PASS"
