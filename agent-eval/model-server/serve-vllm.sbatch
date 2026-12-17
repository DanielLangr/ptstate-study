#!/bin/bash
# vLLM server with an open-weight model in rootless Docker on one A100 80 GB node.
# Only one container job of the user may exist at a time (shared Docker disk image).
#SBATCH --job-name=vllm
#SBATCH --partition=gpu
#SBATCH --nodes=1
#SBATCH --gres=gpu:a100_80:1
#SBATCH --cpus-per-task=16
#SBATCH --output=/home/%u/llm/logs/%x-%j.out
#SBATCH --error=/home/%u/llm/logs/%x-%j.out

IMAGE=${IMAGE:-vllm/vllm-openai:v0.34.0}
MODEL=${MODEL:-Qwen/Qwen3.8-27B}
REVISION=${REVISION:-37561816e66b5b9153b1b64c10968c18c1e6f4a0}
SERVED_NAME=${SERVED_NAME:-qwen3.8-27b}
MAX_MODEL_LEN=${MAX_MODEL_LEN:-131072}
PORT=${PORT:-8000}
EXTRA_ARGS=${EXTRA_ARGS:-}

export PATH="$HOME/bin:$PATH"
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"

echo "Job $SLURM_JOB_ID on $(hostname) started $(date -Is)"
echo "$(hostname)" > "$HOME/llm/current-node"
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

# The Docker daemon starts with the job; wait for it.
for i in $(seq 1 120); do docker info >/dev/null 2>&1 && break; sleep 1; done
docker info >/dev/null 2>&1 || { echo "Docker daemon not available"; exit 1; }

docker rm -f vllm >/dev/null 2>&1
trap 'echo "Stopping container"; docker stop -t 20 vllm >/dev/null 2>&1' TERM INT EXIT

docker pull -q "$IMAGE" || exit 1
docker image inspect --format 'Image {{index .RepoDigests 0}}' "$IMAGE"

docker run --rm --name vllm --gpus all --ipc=host \
    -p "$PORT:8000" \
    -v "$HOME/llm/hf-cache:/root/.cache/huggingface" \
    -e VLLM_API_KEY="$(cat "$HOME/llm/api-key")" \
    "$IMAGE" "$MODEL" \
    --revision "$REVISION" \
    --served-model-name "$SERVED_NAME" \
    --tensor-parallel-size 1 \
    --max-model-len "$MAX_MODEL_LEN" \
    --enable-auto-tool-choice \
    --tool-call-parser qwen3_coder \
    --reasoning-parser qwen3 \
    $EXTRA_ARGS &
wait $!
echo "Server exited with status $? at $(date -Is)"
