#!/bin/sh
# Builds and runs one experiment and stores its results.
#
# Usage: tools/run-experiment.sh EXPERIMENT [ID_FILTER]
#
# Steps (each in a container; the host needs only a container engine):
#   1. expand matrix/EXPERIMENT.yaml into build and run scripts (image ptstate/py, tools/matrix.py);
#   2. build the artifacts, stage by stage, each in the image of its toolchain (ptstate/<toolchain>);
#   3. run all configurations in the image ptstate/runtime (tools/run-lib.sh);
#   4. check the runs (ptstate/py, tools/check.py) and pack the raw output.
# Results go to results/EXPERIMENT/<YYYY-MM-DD>-<machine>/ (a suffix -2, -3, ... if it exists).
# ID_FILTER restricts the run to configurations whose ID contains it (for development; such runs are
# marked as partial in meta.yaml).
#
# Environment: CONTAINER_ENGINE (see tools/engine.sh), MACHINE (default: short host name),
# KEEP_RAW=1 (keep the unpacked raw output next to raw.tar.xz), BUILD_ONLY=1 (only expand the matrix
# and build the artifacts, list the failed builds, and store nothing in results/), BENCH_MODE (the
# command that switches the benchmark mode of the machine, see tools/host/; it is called with "on HOURS"
# before and with "off" after the runs of an experiment that measures time), BENCH_MODE_HOURS (the time
# after which the mode switches itself off, default 6).

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/tools/engine.sh"

if [ $# -lt 1 ]; then
    echo "usage: $0 EXPERIMENT [ID_FILTER]" >&2
    exit 2
fi
exp=$1
filter=${2:-}
matrix="$root/matrix/$exp.yaml"
[ -f "$matrix" ] || { echo "error: no such matrix: $matrix" >&2; exit 1; }

machine=${MACHINE:-$(hostname -s | tr '[:upper:]' '[:lower:]')}
base="$root/results/$exp/$(date +%Y-%m-%d)-$machine"
rdir=$base
n=2
while [ -e "$rdir" ]; do
    rdir="$base-$n"
    n=$((n + 1))
done

bdir="$root/build/$exp"
rm -rf "$bdir"
[ "${BUILD_ONLY:-0}" = 1 ] && rdir="$bdir/out"
mkdir -p "$bdir" "$root/build/probe" "$rdir"

run_in() {
    image=$1
    shift
    "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp \
        -v "$root:/study:ro" -v "$root/build:/build" -v "$rdir:/out" "$IMAGE_PREFIX/$image" "$@"
}

echo "== $exp: expanding the matrix"
run_in py python3 /study/tools/matrix.py "/study/matrix/$exp.yaml" "/build/$exp"
run_in runtime sh -c 'cp /opt/study/probe/probe.h /opt/study/probe/libprobe.so /build/probe/'

for script in $(cd "$bdir" && ls build-*.sh 2>/dev/null | sort -t- -k2,2n); do
    tc=${script#build-*-}
    tc=${tc%.sh}
    echo "== $exp: building ($script)"
    run_in "$tc" sh "/build/$exp/$script"
done

if [ "${BUILD_ONLY:-0}" = 1 ]; then
    echo "== $exp: failed builds:"
    grep -l failed "$bdir"/status/*.status 2>/dev/null | sed 's|.*/||; s|\.status$||' || true
    exit 0
fi

# The experiments that measure time run in the benchmark mode of the machine, if there is a command for it.
timing_experiments="e9"
BENCH_MODE_ON=false
case " $timing_experiments " in
*" $exp "*)
    if [ -n "${BENCH_MODE:-}" ]; then
        echo "== $exp: switching the benchmark mode on"
        trap '$BENCH_MODE off > /dev/null || true' EXIT
        trap 'exit 130' INT TERM
        $BENCH_MODE on "${BENCH_MODE_HOURS:-6}" > /dev/null
        BENCH_MODE_ON=true
    else
        echo "warning: $exp measures time, but BENCH_MODE is not set" >&2
    fi
    ;;
esac
export BENCH_MODE_ON

echo "== $exp: writing metadata"
"$root/tools/meta.sh" "$exp" "$rdir" "$0 $*" "$filter"
cp "$matrix" "$rdir/matrix.yaml"
cp "$bdir/configs.json" "$rdir/configs.json"

echo "== $exp: running"
run_in runtime sh "/build/$exp/run.sh" /out "$filter"
mkdir -p "$rdir/raw/build"
cp -r "$bdir/status/." "$rdir/raw/build/" 2>/dev/null || true

echo "== $exp: checking"
run_in py python3 /study/tools/check.py /out
if [ "${KEEP_RAW:-0}" = 1 ]; then
    run_in py sh -c 'cd /out && tar -cJf raw.tar.xz raw'
else
    run_in py sh -c 'cd /out && tar -cJf raw.tar.xz raw && rm -rf raw'
fi
echo "== $exp: results in ${rdir#"$root"/}"
