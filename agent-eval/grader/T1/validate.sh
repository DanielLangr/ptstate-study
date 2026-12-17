#!/bin/sh
# Validates the grader of task T1.
#
# Usage: agent-eval/grader/T1/validate.sh OUT_DIR [E5_RESULTS_DIR]
#
#   1. Grades the reference solution (agent-eval/reference/T1) and writes the reference set. The reference
#      solution is the strategy "owned_gen" of E5 and must be judged as E5 judged that strategy.
#   2. Grades the unchanged workspace, which does not build and must fail every cell.
#   3. Grades the seven strategies of E5 that require no per-thread and no global call from the program
#      (no call at all, or one process-level finalization), each behind the interface of the task
#      (variant-e5.hpp.in), and compares every cell with the result of E5: the grader must judge them as E5
#      did. The other five strategies of E5 need calls that the host programs of the task do not make.
#
# E5_RESULTS_DIR defaults to the newest run of E5 on this machine under results/e5/. Environment:
# VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=T1
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
. "$root/tools/engine.sh"
. "$root/agent-eval/grader/validate-lib.sh"
[ $# -ge 1 ] || { echo "usage: $0 OUT_DIR [E5_RESULTS_DIR]" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
e5=$(validate_results_dir e5 "${2:-}")

validate_reference

echo "== $task: grading the unchanged workspace and the strategies of E5 (results of E5: ${e5#"$root"/})"
validate_variant initial
strategies="lazy_ptr lazy_tl lazy_pkey owned owned_gen adapter tbb_ets"
checks="reference||strat=owned_gen,proto=boundary,ext=0 initial||FAIL"
for s in $strategies; do
    validate_variant "$s"
    sed "s/@STRAT@/$s/g" "$here/variant-e5.hpp.in" > "$out/src/$s/include/numkit/numkit.hpp"
    checks="$checks $s||strat=$s,proto=boundary,ext=0"
done
# shellcheck disable=SC2086
validate_grade initial $strategies

# shellcheck disable=SC2086
validate_results reference initial $strategies
# shellcheck disable=SC2086
validate_compare "$e5" scen,form,tc $checks
