#!/bin/sh
# Prepares the real-code tasks of the evaluation (R1, R2): everything that is generated and not committed.
#
# Usage: agent-eval/real/prepare.sh
#
#   1. Builds the helper image ptstate/real-prep (Dockerfile) and the agent image ptstate/agent-real
#      (Dockerfile.agent; ptstate/agent must exist, see harness/build-image.sh).
#   2. Fetches the third-party code at the pinned versions (versions.conf) into agent-eval/real/deps
#      (in-container/fetch.sh); nothing is downloaded if it is there already.
#   3. Generates the workspace of every task (agent-eval/tasks/R*/workspace) and the files of its
#      reference solution (agent-eval/reference/R*/) from the third-party code and the committed files
#      of the task (in-container/make-task.sh).
#
# The third-party code is not part of this repository; the generated paths are git-ignored. Only a
# container engine is needed on the host (tools/engine.sh).

set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
. "$root/tools/engine.sh"

# With wslc, containers that are started at the same moment can fail to start: the starts of this user are
# serialized with the lock file of the grader and the harness.
start_gate() {
    [ "$CONTAINER_ENGINE" = wslc ] || return 0
    gate_fifo="$here/deps/.start-gate"
    rm -f "$gate_fifo"
    mkfifo "$gate_fifo"
    flock "/tmp/ptstate-engine-start-$(id -u).lock" sh -c "echo ready > '$gate_fifo'; sleep 2" &
    read -r _ < "$gate_fifo"
    rm -f "$gate_fifo"
}

echo "== building $IMAGE_PREFIX/real-prep"
"$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/real-prep" "$here"
echo "== building $IMAGE_PREFIX/agent-real"
"$CONTAINER_ENGINE" build -t "$IMAGE_PREFIX/agent-real" -f "$here/Dockerfile.agent" "$here"

mkdir -p "$here/deps"
start_gate
# shellcheck disable=SC2086
"$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -v "$here:/real:ro" -v "$here/deps:/deps" \
    "$IMAGE_PREFIX/real-prep" sh /real/in-container/fetch.sh

for task in R1 R2; do
    echo "== $task: workspace and reference solution"
    mkdir -p "$root/agent-eval/tasks/$task/workspace" "$root/agent-eval/reference/$task"
    start_gate
    # shellcheck disable=SC2086
    "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -e HOME=/tmp -v "$root:/study:ro" \
        -v "$root/agent-eval/tasks/$task/workspace:/workspace" -v "$root/agent-eval/reference/$task:/reference" \
        "$IMAGE_PREFIX/real-prep" sh /study/agent-eval/real/in-container/make-task.sh "$task"
done
