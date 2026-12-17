#!/bin/sh
# Runs a command while the self-hosted model server runs as a job of the cluster: submits the job
# (serve-vllm.sbatch in the directory llm of the cluster account), runs the command, and cancels the job
# when the command ends, also when it fails or is interrupted.
#
# Usage: agent-eval/model-server/with-server.sh SSH_HOST HOURS COMMAND [ARG...]
#
#   SSH_HOST   SSH name of the login node of the cluster
#   HOURS      time limit of the job; the job ends by itself after it, whatever happens to this script
#
# The command does not have to wait for the server: a campaign (harness/run_campaign.py --ssh-host) waits
# until the server answers. Environment: MAX_MODEL_LEN (context window of the server, default 200000).

set -eu

[ $# -ge 3 ] || { echo "usage: $0 SSH_HOST HOURS COMMAND [ARG...]" >&2; exit 2; }
host=$1 hours=$2
shift 2
case $hours in ''|*[!0-9]*) echo "error: HOURS must be a whole number" >&2; exit 2 ;; esac

remote() {
    ssh -o BatchMode=yes -o ConnectTimeout=15 "$host" "$1"
}

job=$(remote "sbatch --parsable --time=$hours:00:00 --export=ALL,MAX_MODEL_LEN=${MAX_MODEL_LEN:-200000} \
llm/serve-vllm.sbatch" | tail -n 1 | cut -d';' -f1)
case $job in ''|*[!0-9]*) echo "error: the job was not submitted" >&2; exit 1 ;; esac
echo "$(date '+%Y-%m-%d %H:%M:%S') model server: job $job submitted, time limit $hours h"

cancel() {
    for attempt in 1 2 3 4 5; do
        if remote "scancel $job"; then
            echo "$(date '+%Y-%m-%d %H:%M:%S') model server: job $job cancelled"
            return 0
        fi
        sleep 60
    done
    echo "warning: job $job could not be cancelled; it ends at its time limit" >&2
}
trap cancel EXIT
trap 'exit 130' INT TERM

"$@"
