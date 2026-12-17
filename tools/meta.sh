#!/bin/sh
# Writes meta.yaml of a run of an experiment (see tools/README.md, "Output of a run").
#
# Usage: tools/meta.sh EXPERIMENT RESULTS_DIR COMMAND [ID_FILTER]
#
# Records the commit of this repository (and the diff if the working tree is not clean, in
# RESULTS_DIR/git.diff), the host with the frequency settings of its CPU, the container engine, and the
# IDs of all images of the study.

set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
. "$root/tools/engine.sh"

exp=$1 rdir=$2 cmd=$3 filter=${4:-}

commit=$(git -C "$root" rev-parse HEAD 2>/dev/null || echo unknown)
dirty=false
if [ -n "$(git -C "$root" status --porcelain --untracked-files=no 2>/dev/null)" ]; then
    dirty=true
    git -C "$root" diff HEAD > "$rdir/git.diff"
fi

cpu=$(awk -F': ' '/^model name/ {print $2; exit}' /proc/cpuinfo)
sockets=$(lscpu 2>/dev/null | awk -F': *' '/^Socket\(s\)/ {print $2}')
cores=$(lscpu 2>/dev/null | awk -F': *' '/^Core\(s\) per socket/ {print $2}')
threads=$(lscpu 2>/dev/null | awk -F': *' '/^Thread\(s\) per core/ {print $2}')
mem=$(awk '/^MemTotal/ {printf "%.1f GiB", $2 / 1048576}' /proc/meminfo)
os=$(. /etc/os-release && echo "$PRETTY_NAME")

# Frequency settings of the CPU, as far as the system shows them (a virtual machine may show none).
sys=/sys/devices/system/cpu
freq=""
if [ -r $sys/cpu0/cpufreq/scaling_governor ]; then
    freq="driver $(cat $sys/cpu0/cpufreq/scaling_driver), governor $(cat $sys/cpu*/cpufreq/scaling_governor | sort -u | paste -sd/ -)"
    if [ -r $sys/intel_pstate/no_turbo ]; then
        freq="$freq, turbo $([ "$(cat $sys/intel_pstate/no_turbo)" = 1 ] && echo off || echo on)"
        freq="$freq, performance $(cat $sys/intel_pstate/min_perf_pct) to $(cat $sys/intel_pstate/max_perf_pct) %"
    elif [ -r $sys/cpufreq/boost ]; then
        freq="$freq, turbo $([ "$(cat $sys/cpufreq/boost)" = 0 ] && echo off || echo on)"
    fi
fi
if [ -r $sys/smt/active ]; then
    freq="${freq:+$freq, }SMT $([ "$(cat $sys/smt/active)" = 1 ] && echo on || echo off)"
fi
kernel=$(uname -r)
engine_version=$("$CONTAINER_ENGINE" --version 2>/dev/null | head -n 1)
# The containers may run in another VM or kernel than the shell that calls this script (e.g. wslc).
in_container=$("$CONTAINER_ENGINE" run --rm "$IMAGE_PREFIX/base" sh -c \
    'echo "$(uname -r), $(nproc) CPUs, $(awk "/^MemTotal/ {printf \"%.1f GiB\", \$2 / 1048576}" /proc/meminfo)"')

image_id() {
    "$CONTAINER_ENGINE" image inspect "$1" 2>/dev/null |
        awk -F'"' '/"Id":/ {print $4; exit}'
}

{
    echo "experiment: $exp"
    echo "date: $(date +%Y-%m-%d)"
    echo "time: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "machine: ${MACHINE:-$(hostname -s | tr '[:upper:]' '[:lower:]')}"
    echo "partial: $([ -n "$filter" ] && echo "true  # only IDs containing '$filter'" || echo false)"
    echo "git_commit: $commit"
    echo "git_dirty: $dirty$([ "$dirty" = true ] && echo '  # see git.diff')"
    echo "cpu: \"$cpu, $sockets x $cores x $threads\""
    echo "cpu_frequency: \"${freq:-not available}\""
    echo "benchmark_mode: ${BENCH_MODE_ON:-false}"
    echo "memory: $mem"
    echo "os: \"$os\""
    echo "kernel: \"$kernel\""
    echo "container_engine: \"$CONTAINER_ENGINE ($engine_version)\""
    echo "container_host: \"$in_container\""
    echo "images:"
    for img in base gcc-15 clang-22 icx-2026.2 runtime py; do
        echo "  - name: $IMAGE_PREFIX/$img"
        echo "    id: $(image_id "$IMAGE_PREFIX/$img")"
    done
    echo "command: \"$cmd\""
    echo "notes: \"\""
} > "$rdir/meta.yaml"
