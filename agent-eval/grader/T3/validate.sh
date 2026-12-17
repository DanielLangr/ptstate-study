#!/bin/sh
# Validates the grader of task T3.
#
# Usage: agent-eval/grader/T3/validate.sh OUT_DIR [E5_RESULTS_DIR]
#
#   1. Grades the reference solution (agent-eval/reference/T3) and writes the reference set. Its computing
#      layer is the strategy "adapter" of E5: its cells with the front ends of E5 must be judged as in E5,
#      and its batch front end must pass.
#   2. Grades the unchanged workspace: its batch front end (one thread) must pass, and every front end of E5
#      must fail.
#   3. Grades four strategies of E5 that require no per-thread and no global call from the program, behind
#      the interface of the computing layer (variant-e5.hpp.in, with the unchanged batch front end), and
#      compares their cells with E5. (The batch front end is built without oneTBB, so the batch cells of the
#      variant "tbb_ets" are not built with two of the toolchains; only its cells with E5 are compared.)
#   4. Grades the reference solution with a batch front end that prints a wrong sum: the batch cells must
#      fail (check X2; printed in the result lines, since the comparison uses the criteria of the checker
#      only).
#
# Environment: VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=T3
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR [E5_RESULTS_DIR]" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
e5=$(validate_results_dir e5 "${2:-}")

validate_reference

echo "== $task: grading the variants (results of E5: ${e5#"$root"/})"
strategies="lazy_ptr lazy_tl adapter tbb_ets"
for s in $strategies; do
    validate_variant "$s"
    sed "s/@STRAT@/$s/g" "$here/variant-e5.hpp.in" > "$out/src/$s/app/engine.hpp"
done
validate_variant initial
validate_variant wrongsum
cp -r "$root/agent-eval/reference/$task/." "$out/src/wrongsum/"
sed -i 's/std::printf("sum=%ld\\n", sum.load());/std::printf("sum=%ld\\n", sum.load() + 1);/' "$out/src/wrongsum/app/batch.cpp"
grep -q 'sum.load() + 1' "$out/src/wrongsum/app/batch.cpp"
# shellcheck disable=SC2086
validate_grade initial wrongsum $strategies

# shellcheck disable=SC2086
validate_results reference initial wrongsum $strategies
validate_compare "$e5" scen,form,tc \
    "reference|kind=e5|strat=adapter,proto=boundary,ext=0" \
    "reference|kind=batch|PASS" \
    "initial|kind=e5|FAIL" \
    "initial|kind=batch|PASS" \
    "lazy_ptr|kind=e5|strat=lazy_ptr,proto=boundary,ext=0" \
    "lazy_tl|kind=e5|strat=lazy_tl,proto=boundary,ext=0" \
    "adapter|kind=e5|strat=adapter,proto=boundary,ext=0" \
    "tbb_ets|kind=e5|strat=tbb_ets,proto=boundary,ext=0"
