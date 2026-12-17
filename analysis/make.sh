#!/bin/sh
# Regenerates all tables and figures in analysis/out/ from the newest complete runs of the primary machine in
# results/ (see common.py; ANALYSIS_PRIMARY names another one), and the same in analysis/out-<machine>/ from
# the newest runs of every other machine that has a complete run of every experiment.
#
# Usage: analysis/make.sh [SCRIPT...]     (default: all e*.py; runs in the image ptstate/py)
#
# At the end, analysis/check-findings.py checks the findings registry (analysis/findings.yaml) against the
# tables of every machine; the exit status is 1 if a finding does not hold.

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/tools/engine.sh"

cd "$root/analysis"
[ $# -gt 0 ] || set -- $(ls e*.py | sort -V)

py() {  # py MACHINE ARG...: python3 in the image, for the runs of a machine ("" for the primary one)
    machine=$1
    shift
    "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -e MPLCONFIGDIR=/tmp -e ANALYSIS_MACHINE="$machine" \
        -e ANALYSIS_PRIMARY="${ANALYSIS_PRIMARY:-}" \
        -v "$root:/study" -w /study/analysis "$IMAGE_PREFIX/py" python3 "$@"
}

machines=$(py "" -c 'import common; print(" ".join(common.machines()))')
primary=${machines%% *}
for machine in $machines; do
    [ "$machine" != "$primary" ] || machine=""
    for script in "$@"; do
        echo "== $script${machine:+ ($machine)}"
        py "$machine" "$script" > /dev/null
    done
done
echo "== findings"
py "" check-findings.py
