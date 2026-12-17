#!/bin/sh
# Validates the grader of task T2.
#
# Usage: agent-eval/grader/T2/validate.sh OUT_DIR [E5_RESULTS_DIR]
#
#   1. Grades the reference solution (agent-eval/reference/T2) and writes the reference set.
#   2. Grades the unchanged workspace of the task and four strategies of E5 behind the interface of the
#      library (variant-e5.hpp.in), and compares the cells with E5 where the calls of the host programs are
#      those of E5:
#        - the unchanged workspace is the strategy "explicit": as E5 for existing programs, and it fails
#          every cell of the new programs;
#        - "explicit" and "explicit_idem" for existing programs, with the protocols "boundary" and "naive";
#        - "owned_gen" and "lazy_tl" for new programs (in E5: one finalization call, or none).
#
# Environment: VALIDATE_PARALLEL (gradings at a time, default 3), and that of grade.sh.

set -eu

task=T2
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
strategies="explicit explicit_idem owned_gen lazy_tl"
for s in $strategies; do
    mkdir -p "$out/src/$s/include/tabkit"
    sed "s/@STRAT@/$s/g" "$here/variant-e5.hpp.in" > "$out/src/$s/include/tabkit/tabkit.hpp"
done
mkdir -p "$out/src"
rm -rf "$out/src/initial"
cp -r "$root/agent-eval/tasks/$task/workspace" "$out/src/initial"
# shellcheck disable=SC2086
validate_grade initial $strategies

validate_compare "$e5" scen,form,tc \
    "initial|proto=old,calls=boundary|strat=explicit,proto=boundary,ext=0" \
    "initial|proto=old,calls=naive|strat=explicit,proto=naive,ext=0" \
    "initial|proto=new|FAIL" \
    "explicit|proto=old,calls=boundary|strat=explicit,proto=boundary,ext=0" \
    "explicit|proto=old,calls=naive|strat=explicit,proto=naive,ext=0" \
    "explicit|proto=new|FAIL" \
    "explicit_idem|proto=old,calls=boundary|strat=explicit_idem,proto=boundary,ext=0" \
    "explicit_idem|proto=old,calls=naive|strat=explicit_idem,proto=naive,ext=0" \
    "owned_gen|proto=new|strat=owned_gen,proto=boundary,ext=0" \
    "owned_gen|proto=old,calls=boundary|strat=owned_gen,proto=boundary,ext=0" \
    "lazy_tl|proto=new|strat=lazy_tl,proto=boundary,ext=0"
