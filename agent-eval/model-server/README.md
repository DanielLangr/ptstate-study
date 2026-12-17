# Self-hosted model server

`serve-vllm.sbatch` starts an LLM server with an open-weight model on one GPU node of a Slurm cluster, in
rootless Docker. It is the setup for running the agent of the evaluation with a self-hosted model instead of a
hosted one. The agent itself does not run on the cluster; it reaches the server through an SSH tunnel.

Status: the script was tested end to end on 2026-12-07 and served the pilot of the evaluation on 2026-12-08
(Claude Code 2.1.312). The settings found there are listed under [Settings of the evaluation](#settings-of-the-evaluation);
they are those of the pilot and are not frozen.

## What is pinned

| Item   | Value |
|--------|-------|
| Server | vLLM 0.34.0, image `vllm/vllm-openai:v0.34.0`, digest `sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1` |
| Model  | `Qwen/Qwen3.8-27B` (Apache-2.0), revision `37561816e66b5b9153b1b64c10968c18c1e6f4a0`, unquantized (BF16, 55.6 GB) |
| Flags  | `--enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3 --max-model-len 131072` (the default of the script; the evaluation uses 200000, see below) |
| Sampling | the model's `generation_config.json`: temperature 1.0, top-p 0.95, top-k 20 |

The model is served under the name `qwen3.8-27b`. vLLM implements the Anthropic Messages API (`/v1/messages`),
so Claude Code uses the server directly, without a proxy.

## Requirements

- A Slurm cluster with a node that has one NVIDIA GPU with 80 GB of memory, the NVIDIA container toolkit, and
  access to the internet (for the first pull of the image and the first download of the weights).
- Rootless Docker installed for the user (`docker` in `~/bin`).
- About 60 GB in the home directory for the weights, and about 25 GB in the storage of Docker for the image.
- `~/llm/api-key`: a file with the key that the server will require, readable only by the user.

The `#SBATCH` lines are specific to the cluster that was used (partition `gpu`, GPU type `a100_80`); adapt them
elsewhere. The script sets no time limit; pass one with `sbatch --time=...`.

## Use

On the cluster, with the script in `~/llm/`:

```bash
sbatch --time=24:00:00 --export=ALL,MAX_MODEL_LEN=200000 ~/llm/serve-vllm.sbatch
```

(`--export` overrides a default of the script; without it, the context window is 131,072 tokens.)

The log is `~/llm/logs/vllm-<jobid>.out`; the server is ready when it prints `Application startup complete`
(about 20 minutes on the first run, about 3 minutes afterwards). The script writes the name of the node to
`~/llm/current-node`.

On the agent host, forward a local port to the server (`cluster` stands for the SSH name of the login node):

```bash
ssh -N -L 127.0.0.1:18000:$(ssh cluster cat llm/current-node):8000 cluster
```

Settings for Claude Code:

| Variable or option | Value |
|--------------------|-------|
| `ANTHROPIC_BASE_URL` | `http://127.0.0.1:18000` |
| `ANTHROPIC_AUTH_TOKEN` | the key (the server accepts it only as a Bearer token) |
| `ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL` | `qwen3.8-27b` |
| `CLAUDE_CONFIG_DIR` | a directory separate from the user's own configuration |
| `--effort` | `low`, `medium`, or `xhigh`; the default `high` is rejected by the chat template of the model |

Stop the server with `scancel <jobid>`.

`with-server.sh SSH_HOST HOURS COMMAND...` does the three steps around a command: it submits the job with
the time limit of `HOURS` (and the context window `MAX_MODEL_LEN`, default 200000), runs the command, and
cancels the job when the command ends. It is meant for campaigns that run unattended on a machine that
reaches the login node by itself (`harness/README.md`, "Unattended campaigns").

## Settings of the evaluation

Found with the pilot of 2026-12-08:

| Setting | Value | Reason |
|---------|-------|--------|
| Context window | `MAX_MODEL_LEN=200000` | Claude Code assumes 200,000 tokens for a model that it does not know; the server starts with this value (see the measurements) |
| `--effort` | `medium` | as tested; `low` did not shorten the reasoning (below) |
| Reasoning budget | 8,000 tokens per response, set by the gateway of the harness (`--thinking-budget-qwen 8000`) | without it, no session finished the task it was tried on (below) |
| Parallel sessions | 7 | the throughput grows up to seven sessions (see the measurements); the pilot started with four and was resumed with seven |
| Time limit of a run | 120 minutes (60 in the pilot of 2026-12-08) | with 60 minutes, every session of four of the seven tasks of the pilot reached the limit |

**Reasoning.** Claude Code sends `thinking: {"type": "adaptive"}` for a model that it does not know, whatever
`MAX_THINKING_TOKENS`, `--max-thinking-tokens`, or the capability variables say (those are ignored for a
server reached through `ANTHROPIC_BASE_URL`), and it omits the member when thinking is switched off. The
server then lets the model reason without a limit, and the effort only adds a sentence to the prompt. On task
T1 of the evaluation, two sessions with a time limit of 60 minutes (effort `low` and `medium`) each reasoned
up to the limit of the output of a response (32,000 tokens, about 21 minutes) twice, about 125,000 tokens of
reasoning in all; one wrote a single file, the other none. A session with a limit of 30 minutes wrote one
file and did not finish either. The server supports a fixed budget (`thinking: {"type": "enabled",
"budget_tokens": N}`, which it enforces by ending the reasoning), so the gateway of the harness sets it in
every request (`agent-eval/harness/README.md`). With 8,000 tokens, a session on T1 started to edit after
7 minutes. The value 8,000 is a first choice, not a tuned one.

**System reminders.** The server merges the system messages that Claude Code sends inside a conversation
into the leading system prompt, which invalidates its prompt cache at each of them. Over the whole job of
the pilot (889 requests, 38.1 million prompt tokens, 1.7 million generated tokens), the server spent 5.9 % of
the inference time on prompts (6,590 s of 112,554 s), and 58 % of the prompt tokens came from the cache, so
this is left as it is.

## Measured on one NVIDIA A100 80 GB

- GPU memory: 53.6 GiB for the weights, about 21 GiB for the KV cache: 331,983 tokens with a context window
  of 200,000 tokens (1.66 sessions with a full context; a typical session of the pilot used 20,000 to 60,000).
  Requests that do not fit wait; they do not fail.
- Output tokens per second, all sessions together: 26 with one session, 53 with two, 72 with three, 118 with
  five, and with seven a median of 123 over the intervals of the server log in which seven requests were
  running (90th percentile 141).
- With seven sessions, requests waited for room in the KV cache at times: 4,204 s of waiting in all, next to
  112,554 s of inference.
- Prompt processing is small next to generation (see above).

## Open points

- The reasoning budget (8,000 tokens) is a first choice, not a tuned one. Whether 120 minutes suffice for the
  sessions to end by themselves is not yet measured.
- The cost in USD that Claude Code reports for this model has no meaning; only token counts and wall time are
  usable. For a run that reached the time limit, the CLI reports no token counts.
