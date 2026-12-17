#!/bin/sh
# Runs the configurations of a generated run script in parallel; runs in the image ptstate/runtime.
#
# Usage: run-parallel.sh RUN_SCRIPT OUT_DIR JOBS
#
# tools/matrix.py generates a run script with one "run_config ..." line per configuration, to be run one
# after another. The configurations are independent (each writes into its own directory), so the grader
# runs JOBS of them at a time.
#
# Load. The runs have a time limit, and on an overloaded machine a correct program exceeds it (programs
# with a thread pool take ten times longer when several gradings run side by side). Two measures keep the
# verdicts independent of the load:
#
#   - If the directory /slots exists (grade.sh mounts one directory of the host into all gradings), a
#     configuration runs only while it holds one of GRADE_SLOTS lock files there (default 4). This limits
#     the configurations that run at the same time on the machine, whatever the number of gradings.
#   - A configuration with a run that timed out is run once more after the parallel pass, and the second
#     result replaces the first. At most MAX_RETRY configurations are repeated (many timeouts mean a
#     program that hangs, and repeating them all would take long). OUT_DIR/timeouts-retried.txt and
#     OUT_DIR/timeouts-not-retried.txt list the configurations. A program that hangs in some runs only can
#     pass this way; the lists make such cases visible.
set -eu
script=$1 out=$2 jobs=$3
slots=${GRADE_SLOTS:-4}
MAX_RETRY=20
tmp=$(mktemp -d)
n=0
grep '^run_config ' "$script" | while IFS= read -r line; do
    n=$((n + 1))
    {
        echo "out=$out; filter=; mkdir -p \"\$out/raw\""
        echo ". /study/tools/run-lib.sh"
        echo "$line"
    } > "$tmp/job-$(printf '%05d' "$n").sh"
done

# Runs a job script while holding a slot (if there are slots).
cat > "$tmp/with-slot.sh" <<'EOS'
job=$1 slots=$2
if [ ! -d /slots ]; then
    exec sh "$job"
fi
while :; do
    i=1
    while [ "$i" -le "$slots" ]; do
        status=0
        flock -n -o -E 99 "/slots/slot-$i" sh "$job" || status=$?
        [ "$status" = 99 ] || exit "$status"
        i=$((i + 1))
    done
    sleep 0.3
done
EOS
ls "$tmp"/job-*.sh | xargs -P "$jobs" -I{} sh "$tmp/with-slot.sh" {} "$slots" > "$out/run.log" 2>&1

timed_out() {  # exit.json of a run: timeout, or killed after the grace period
    grep -q -e '"timeout": true' -e '"exit": 137,' "$1" 2>/dev/null
}
rm -f "$out/timeouts-retried.txt" "$out/timeouts-not-retried.txt"
retried=0
for job in "$tmp"/job-*.sh; do
    id=$(run_config() { printf '%s\n' "$1"; }; eval "$(sed -n 3p "$job")")
    d="$out/raw/$id"
    hit=0
    for e in "$d"/rep-*/exit.json; do
        if timed_out "$e"; then hit=1; fi
    done
    [ "$hit" = 1 ] || continue
    if [ "$retried" -ge "$MAX_RETRY" ]; then
        echo "$id" >> "$out/timeouts-not-retried.txt"
        continue
    fi
    retried=$((retried + 1))
    echo "$id" >> "$out/timeouts-retried.txt"
    rm -rf "$d"
    echo "== $id: repeated (a run timed out)" >> "$out/run.log"
    sh "$tmp/with-slot.sh" "$job" "$slots" >> "$out/run.log" 2>&1
done
rm -rf "$tmp"
