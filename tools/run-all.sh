#!/bin/sh
# Runs all experiments one after the other, verifies the controls of the checker (E0), and regenerates
# the tables and figures.
#
# Usage: tools/run-all.sh [EXPERIMENT...]     (default: e0 e1 ... e9)
#
# The working tree must be clean, so that all results come from one commit. Environment as for
# tools/run-experiment.sh; ANALYSIS=0 skips the regeneration of the tables and figures (for a machine that
# only runs the experiments). Stops at the first experiment that fails to run; a log of each experiment is
# written to build/logs/.

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
[ $# -gt 0 ] || set -- e0 e1 e2 e3 e4 e5 e6 e7 e8 e9

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "error: the working tree has uncommitted changes" >&2
    exit 1
fi

mkdir -p build/logs
for exp in "$@"; do
    echo "== $exp: started $(date +%H:%M:%S)"
    tools/run-experiment.sh "$exp" > "build/logs/$exp.log" 2>&1 || {
        echo "error: $exp failed; see build/logs/$exp.log" >&2
        exit 1
    }
    tail -n 2 "build/logs/$exp.log"
    if [ "$exp" = e0 ]; then
        . "$root/tools/engine.sh"
        run=$(ls -d results/e0/* | tail -n 1)
        "$CONTAINER_ENGINE" run --rm -v "$root:/study" -w /study "$IMAGE_PREFIX/py" \
            python3 tools/tests/check-controls.py "$run"
    fi
done
[ "${ANALYSIS:-1}" = 0 ] || analysis/make.sh
