#!/bin/sh
# Runs one agent session inside the agent container (image ptstate/agent); called by run_one.py.
#
# Mounts: /in (read-only: workspace/ and statement.md), /out (results), /harness (this directory).
# Environment: AGENT_MODEL, AGENT_TIMEOUT (seconds), AGENT_EFFORT (optional), and the variables that give
# the CLI access to the model.
#
# The workspace is copied to /work on the file system of the container, so that the agent works on an
# ordinary Linux file system whatever the container engine does with mounted directories. There it
# becomes a git repository whose first commit is the initial state, including the files of the condition.
# The transcript (stream-json) goes to the standard output; the final workspace is copied to
# /out/workspace when the agent ends or the time limit is reached.

set -u

mkdir -p /work
cp -r /in/workspace/. /work/
cd /work || exit 97
# Mounted directories may not carry the file modes of the host; set them the same way everywhere.
find . -mindepth 1 -type d -exec chmod 755 {} +
find . -type f -exec chmod 644 {} +
grep -rlIZ -e '^#!' . 2> /dev/null | xargs -0 -r chmod 755
git init -q . && git add -A && git commit -q -m "Initial state" > /dev/null 2>&1

claude --version > /out/cli-version.txt 2>&1

set -- -p --output-format stream-json --verbose --permission-mode bypassPermissions \
    --disallowedTools "WebFetch,WebSearch" --model "$AGENT_MODEL"
if [ -n "${AGENT_EFFORT:-}" ]; then
    set -- "$@" --effort "$AGENT_EFFORT"
fi

# The transcript is written to a file and streamed from there, so that this script can watch it.
: > /tmp/transcript.jsonl
tail -n +1 -f /tmp/transcript.jsonl &
tail_pid=$!
timeout -k 30 "$AGENT_TIMEOUT" claude "$@" < /in/statement.md > /tmp/transcript.jsonl 2> /out/stderr.txt &
agent_pid=$!
# The CLI can report its final result and keep running, when the agent left a command running in the
# background. Such a session is over: it is ended 20 s after the result, and the run counts as completed.
(
    while kill -0 "$agent_pid" 2> /dev/null; do
        if grep -q '^{"type":"result"' /tmp/transcript.jsonl; then
            sleep 20
            if kill -0 "$agent_pid" 2> /dev/null; then
                echo 1 > /out/ended-after-result
                kill "$agent_pid" 2> /dev/null
            fi
            break
        fi
        sleep 2
    done
) &
wait "$agent_pid"
status=$?
echo "$status" > /out/exit-status
sleep 1
kill "$tail_pid" 2> /dev/null

mkdir -p /out/workspace
tar -C /work --exclude=./.git -cf - . | tar -C /out/workspace --no-same-owner -xf - 2> /dev/null
git -C /work status --porcelain > /out/git-status.txt 2> /dev/null
git -C /work log --oneline > /out/git-log.txt 2> /dev/null
exit 0
