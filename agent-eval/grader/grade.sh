#!/bin/sh
# Grades the result of one agent run (or a reference solution, or a variant used to validate the grader).
#
# Usage: agent-eval/grader/grade.sh TASK WORKSPACE_DIR OUT_DIR
#
# TASK names a directory of this directory (matrix.yaml, task.conf, and the sources of the grading
# programs). From WORKSPACE_DIR, only the paths that task.conf lists as deliverable are taken, and the
# protected files are restored from the pristine workspace of the task. The submission is then built into
# the grading programs with all toolchains and run as the experiments of the study are (tools/matrix.py,
# tools/run-lib.sh, tools/check.py), and summarize.py writes OUT_DIR/result.json.
#
# Exit status 0: the grading completed (whatever its result). OUT_DIR keeps the processed tables, the build
# logs, and the packed raw output.
#
# Environment: CONTAINER_ENGINE (see tools/engine.sh), GRADE_JOBS (configurations of this grading run in
# parallel, default 4), GRADE_SLOTS (configurations of all gradings of this user run in parallel on the
# machine, default 4; see run-parallel.sh, also for runs that are repeated), KEEP_RAW=1 (keep the unpacked
# raw output).

set -eu

root=$(cd "$(dirname "$0")/../.." && pwd)
. "$root/tools/engine.sh"

if [ $# -ne 3 ]; then
    echo "usage: $0 TASK WORKSPACE_DIR OUT_DIR" >&2
    exit 2
fi
task=$1
ws=$(cd "$2" && pwd)
mkdir -p "$3"
out=$(cd "$3" && pwd)
gdir="$root/agent-eval/grader/$task"
pristine="$root/agent-eval/tasks/$task/workspace"
[ -f "$gdir/matrix.yaml" ] || { echo "error: no grader for task $task" >&2; exit 1; }
. "$gdir/task.conf"
jobs=${GRADE_JOBS:-4}
# Lock files that limit the configurations that all gradings of this user run at the same time.
slotdir="/tmp/ptstate-grade-slots-$(id -u)"
mkdir -p "$slotdir"

# Stage the submission: deliverable paths from the workspace, protected files from the pristine copy.
rm -rf "$out/submission" "$out/build" "$out/raw" "$out/processed"
mkdir -p "$out/submission" "$out/build/probe"
for p in $DELIVERABLE; do
    if [ -e "$ws/$p" ]; then
        mkdir -p "$out/submission/$(dirname "$p")"
        cp -r "$ws/$p" "$out/submission/$p"
    fi
done
for p in $PROTECTED; do
    mkdir -p "$out/submission/$(dirname "$p")"
    cp "$pristine/$p" "$out/submission/$p"
done

# With wslc, containers that are started at the same moment can fail to start. The starts of this user are
# therefore serialized with a lock file (shared with the harness), which is held for two seconds after a
# start.
start_gate() {
    [ "$CONTAINER_ENGINE" = wslc ] || return 0
    gate_fifo="$out/.start-gate"
    rm -f "$gate_fifo"
    mkfifo "$gate_fifo"
    flock "/tmp/ptstate-engine-start-$(id -u).lock" sh -c "echo ready > '$gate_fifo'; sleep 2" &
    read -r _ < "$gate_fifo"
    rm -f "$gate_fifo"
}

run_in() {
    image=$1
    shift
    start_gate
    "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp \
        -v "$root:/study:ro" -v "$out/build:/build" -v "$out:/out" -v "$out/submission:/submission:ro" \
        -v "$slotdir:/slots" -e GRADE_SLOTS="${GRADE_SLOTS:-4}" \
        "$IMAGE_PREFIX/$image" "$@"
}

exp=$(awk '/^experiment:/ {print $2; exit}' "$gdir/matrix.yaml")
bdir="$out/build/$exp"

run_in py python3 /study/tools/matrix.py "/study/agent-eval/grader/$task/matrix.yaml" "/build/$exp" > "$out/grade.log"
run_in runtime sh -c 'cp /opt/study/probe/probe.h /opt/study/probe/libprobe.so /build/probe/'
for script in $(cd "$bdir" && ls build-*.sh 2>/dev/null | sort -t- -k2,2n); do
    tc=${script#build-*-}
    tc=${tc%.sh}
    run_in "$tc" sh "/build/$exp/$script" >> "$out/grade.log" 2>&1
done
cp "$bdir/configs.json" "$out/configs.json"

run_in runtime sh /study/agent-eval/grader/run-parallel.sh "/build/$exp/run.sh" /out "$jobs"
mkdir -p "$out/raw/build"
cp -r "$bdir/status/." "$out/raw/build/" 2>/dev/null || true

run_in py python3 /study/tools/check.py /out >> "$out/grade.log"
run_in py python3 /study/agent-eval/grader/summarize.py "$task" /out "$LOCAL" "${MAX_ALLOC_PER_USE:-0}" >> "$out/grade.log"
if [ "${KEEP_RAW:-0}" = 1 ]; then
    run_in py sh -c 'cd /out && tar -cJf raw.tar.xz raw'
else
    run_in py sh -c 'cd /out && tar -cJf raw.tar.xz raw && rm -rf raw'
fi
rm -rf "$out/build"
tail -n 1 "$out/grade.log"
