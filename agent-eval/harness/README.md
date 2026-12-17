# Harness of the agent evaluation

The scripts in this directory run a coding agent on the tasks of `agent-eval/tasks/` and record what it did
and what it consumed. One run is one session of the agent, without interaction, in a disposable container; a
campaign is every task in every condition with every model configuration, several times.

The agent is Claude Code in headless mode. It works in the image `ptstate/agent`, which is the GCC toolchain
of the study plus the agent CLI. The grading (`agent-eval/grader/`) is separate and uses all toolchains.

## Requirements on the host

- A container engine (Docker, Podman, or `wslc`), selected as in `tools/engine.sh`.
- Python 3.10 or newer, standard library only. Unlike the experiments of the study, the runner is a program
  on the host, since it starts and supervises containers.
- For the hosted model: a Claude Code settings file whose `env` block gives API access (`--api-settings`).
- For the self-hosted model: `ssh` access to the login node in front of the server started by
  `agent-eval/model-server/serve-vllm.sbatch`, or the address of a server that is already reachable.

Keys are read at run time and passed to the container in a temporary file that only the user can read. They
are not written to the results; the stored transcripts and logs are filtered for them.

## Agent image

```bash
agent-eval/harness/build-image.sh
```

builds `ptstate/agent` from `ptstate/gcc-15` (which must exist, see `tools/build-toolchains.sh`):

| Content | Version |
|---------|---------|
| GCC with libgomp | as in `ptstate/gcc-15` (`g++-15`, also under the names `g++`, `gcc`, `c++`, `cc`), `make` |
| Agent CLI | Claude Code 2.1.312, the binary of the npm package `@anthropic-ai/claude-code-linux-x64`, verified by its SHA-512 checksum |
| git | 2.53.0 |

oneTBB, which the toolchain image contains, is removed. The image has no Python, no debugger, no valgrind,
and no download tool. The container runs with the user and group ID of the calling user.

A task whose library needs more from the system names its own image in the one-line file
`tasks/<task>/agent-image`; the harness then runs the agent of that task in this image and records it in
`meta.yaml` (`agent_images_of_tasks`). Such an image is built from `ptstate/agent` and differs only in the
added packages (R1 and R2: `ptstate/agent-real`, see `../real/README.md`).

## Conditions

The task statement (`tasks/<task>/statement.md`) is the prompt and is the same in all conditions. The
conditions differ in what is added to the workspace before the run:

| Condition | Added to the workspace |
|-----------|------------------------|
| `control` | nothing |
| `hint` | `CLAUDE.md` with one sentence: "This code may be used from threads created by any threading API; per-thread state must be managed correctly and portably." |
| `guidelines` | `CLAUDE.md` with the content of `AGENTS.md` of the guidelines; their skills in `.claude/skills/`, with `evidence.md` next to them |

The guidelines are taken from `agent-eval/guidelines` (a submodule; `--guidelines` names another directory),
and their commit is recorded. In the container, the workspace is a git repository whose first commit holds
the task files and the files of the condition. Every run starts in a new container, so the configuration
directory of the CLI, including its memory, is empty at the start of each run.

## Model configurations

| Name | Model | Access |
|------|-------|--------|
| `sonnet` | `claude-sonnet-5-5` | the API access of the settings file; all model slots of the CLI except the small one are set to this model, the small one keeps the value of the settings file |
| `qwen` | `qwen3.8-27b` | the self-hosted server of `agent-eval/model-server/`; all model slots are set to this model; `--effort medium` unless changed |

The CLI asks a model that it does not know for reasoning whose length the model chooses, and it offers no
setting that changes this for such a model. The self-hosted model then reasons until it reaches the limit of
the output of a response (32,000 tokens) before it acts. With `--thinking-budget-qwen N` (campaign) or
`--thinking-budget N` (one run), the gateway of the sandbox network therefore sets the member `thinking` of
every request to the server to a fixed budget of N tokens, which the server enforces; it changes nothing else
in a request. This needs the restricted network. The budget is recorded (`thinking_budget` in `run.json`,
`thinking_budget_tokens` in `meta.yaml`).

The model is always named by its full identifier. The models that a run actually used are in its record
(`tokens_by_model`).

For the self-hosted model, the runner reads the key and the name of the node over SSH (`--ssh-host`, or the
environment variable `LLM_SSH_HOST`; files `api-key` and `current-node` in `--remote-dir`, default `llm`),
starts the tunnel, and checks the server (`GET /v1/models`) before every run; if the server does not answer,
it restarts the tunnel and waits. The tunnel listens on the address of the host that containers can reach
(detected; `--tunnel-bind` overrides it), not on the loopback address. Alternatively, `--qwen-url` names a
server that is already reachable, with its key in the environment variable `LLM_API_KEY`.

## Network of the sandbox

By default (`--network restricted`), the agent container is attached only to an internal container network.
A gateway container (`in-container/proxy.py` in `ptstate/py`) is the only way out: it forwards connections to
the host of the hosted model and to the self-hosted server and refuses everything else. Connections to the
hosted model are encrypted end to end; requests to the self-hosted server pass in clear text, and the gateway
can set their reasoning budget (see above). Its log
(`gateway.log`) lists every connection that it allowed or refused. The web tools of the CLI (`WebFetch`,
`WebSearch`) are disabled in addition, and the CLI runs with its non-essential traffic switched off.

`--network open` uses the default network of the engine instead; then only the disabled web tools and the
missing download tools in the image limit what the agent can reach.

## One run

```bash
agent-eval/harness/run_one.py --task T1 --condition guidelines --config sonnet --run-dir /tmp/run1
```

The run directory must not exist. It receives:

| File | Content |
|------|---------|
| `input/` | the initial workspace (with the files of the condition) and the statement |
| `workspace/` | the final workspace, without `.git` |
| `transcript.jsonl` | the `stream-json` output of the CLI |
| `stderr.txt` | the standard error output of the CLI |
| `diff.patch` | what the agent changed: new, changed, and deleted files |
| `git-status.txt`, `git-log.txt` | the state of the repository in the container at the end |
| `gateway.log` | the connections of the sandbox (restricted network) |
| `run.json` | the record of the run |
| `grade/`, `grade.log` | the result and the output of the grader (unless `--no-grade`) |

The agent is called as `claude -p --output-format stream-json --verbose --permission-mode bypassPermissions
--disallowedTools WebFetch,WebSearch --model <model> [--effort <level>]`, with the statement on its standard
input and a time limit of 30 minutes (`--timeout`, in seconds), after which it is terminated.

Fields of `run.json`:

- `task`, `condition`, `config`, `run_id`, `rep`, `order` (position in the order of the campaign);
- `model`, `small_model`, `effort`, `extra_env`, `cli_version`, `image_id`, `network`, `study_commit`,
  `guidelines_commit`, `condition_files`;
- `start`, `end`, `wall_s`, `duration_ms` and `duration_api_ms` (as reported by the CLI), `num_turns`;
- `status`: `completed` (the agent ended by itself), `timeout` (time limit), `agent_error` (the session
  ended with an error that is not one of the infrastructure), `infra_error` (see below); `result_event` says
  whether the CLI reported a final result. The CLI can do so and keep running, when the agent left a command
  running in the background; such a session is ended 20 s after the result and counts as `completed`
  (`ended_after_result`);
- `tokens`: `input`, `output`, `cache_creation`, `cache_read`, and `total`, summed over all models;
  `tokens_by_model`; `tokens_source` (the final report of the CLI, or, when a run was terminated, the sum over
  the messages of the transcript, which misses requests outside the conversation); `cost_usd` as reported by
  the CLI (not available for a terminated run, and without meaning for the self-hosted model);
- `thinking_tokens_estimated`: the sum of the progress events that the CLI emits while the model reasons
  (an estimate of the CLI; these events, one per token with some servers, are not stored in the transcript);
- `skills_available` (as listed by the CLI at the start), `skills_loaded` (uses of the `Skill` tool),
  `guideline_files_read` (files of the guidelines named in other tool calls), `guidelines_used` (either of
  the two); `tool_uses` (number of calls per tool);
- `files_added`, `files_changed`, `files_deleted`; `result_text` (the final message, shortened).

A run has the status `infra_error` if the container did not start, or if the session ended with an error of
the connection or of the service (connection refused or reset, time-out of a request, HTTP 401, 403, 429, or
5xx, a rejected setting). Such a run says nothing about the agent; it is repeated and never counted.

## Campaign

```bash
agent-eval/harness/run_campaign.py --out results/e10/<date>-<machine>-pilot \
    --tasks T0,T1,T2 --runs 2 --budget-usd 150 --stop-at 08:00 --ssh-host <login node>
```

| Option | Meaning |
|--------|---------|
| `--tasks`, `--conditions`, `--configs` | comma-separated lists (default: all three conditions, both configurations) |
| `--runs` | runs per task, condition, and configuration |
| `--seed` | seed of the order (default: random, recorded) |
| `--parallel-sonnet`, `--parallel-qwen` | runs at the same time per configuration (default 3 and 1) |
| `--budget-usd` | no new run of the hosted model once the reported cost of its runs reaches this value |
| `--stop-at HH:MM` | no new run after this time of day |
| `--timeout`, `--effort-qwen`, `--thinking-budget-qwen`, `--effort-sonnet`, `--env NAME=VALUE` | settings of every run |
| `--max-infra-retries`, `--infra-backoff` | repetitions of a run after a failure of the infrastructure (default 5, first after 30 s, doubling) |
| `--grade-parallel`, `--grade-timeout`, `--no-grade`, `--grade-only` | grading of the finished runs |
| `--dry-run` | neither agent nor grader; tests the runner (see `FAKE_INFRA`, `FAKE_COST`, `FAKE_SLEEP` in the script) |

Order: for each configuration, round *r* contains run *r* of every task and condition in random order, so the
conditions are interleaved and an interrupted campaign is balanced. The two configurations run side by side.

The output directory receives `plan.json` (settings, seed, order), `meta.yaml` (written by `tools/meta.sh`,
with a block `agent_eval` for the settings of the campaign), `runs/<run id>/` per run, `runs.csv` (one row
per run with status, time, tokens, cost, use of the guidelines, and the grading), `gateway.log`, and
`campaign.log`. A run that failed for a reason of the infrastructure is kept as `runs/<run id>.infra-<n>/`.

Values that belong to the machine or the user are not recorded: in the command of `meta.yaml`, the values of
`--ssh-host`, `--remote-dir`, `--tunnel-bind`, `--qwen-url`, and `--api-settings` are replaced by `<set>` and
absolute paths are given relative to the repository; in `gateway.log`, the address of the self-hosted server
is replaced by `<model-server>`. (The results of the pilot of 2026-12-08 were written before this.)

When all runs are graded, a run is graded a second time if a cell of the reference set failed in which a
run of the hidden programs hit its time limit: such a failure can come from the load of the machine during
the campaign. The second grading runs alone; it is the one that counts (`grade/`), and the first is kept as
`grade.first/` with `grade.first.log`. `runs.csv` gives the outcome of the first grading in the column
`first_grading_portable_success` (empty for runs graded once). `--no-regrade` switches this off.

A campaign can be interrupted (the running sessions finish, no new one starts) and started again with the
same output directory: finished runs are kept, the plan is read from `plan.json`, and the cost of the earlier
runs counts for the budget. Finished runs are graded while later ones run; `--grade-only` grades the runs of
an existing campaign that have no grade yet.

### Unattended campaigns

A campaign needs no terminal and no supervision. On a machine with systemd it can run as a unit of the
user, which continues when the session that started it ends (the user needs `loginctl enable-linger`):

```bash
systemd-run --user --unit=campaign --collect -p WorkingDirectory=$PWD sh -c \
    'agent-eval/model-server/with-server.sh <login node> 16 \
     agent-eval/harness/run_campaign.py --out results/e10/<date>-<machine> --ssh-host <login node> ... \
     > campaign-output.log 2>&1'
```

`agent-eval/model-server/with-server.sh` submits the job of the self-hosted server, runs the command, and
cancels the job when the command ends; a campaign waits until the server answers, however long the job
waits in the queue. Without the self-hosted configuration, the campaign is started directly.
`systemctl --user stop campaign` interrupts it as described above.

While gradings run, the machine should do nothing else that takes its processors: runs of the hidden
programs have time limits, and a loaded machine makes programs cross them (seen in the second pilot of
2026-12-08, where a build ran next to the gradings).

With rootless Podman, the gateway of the sandbox network starts on the default bridge network of Podman
(`podman`), because no further network can be attached to a container that was started without one.

## Limitations

- The budget is checked before a run starts; with several runs at the same time, the cost can exceed it by
  the runs that are in progress. The CLI reports no cost for a run that was terminated at the time limit, so
  such runs do not count for the budget.
- The restricted network was tested with `wslc`; with Docker it uses the same commands, with rootless Podman
  it is untested.
- With `wslc`, containers that start at the same moment with mounted directories can fail to start. The
  runner therefore starts its containers one after another (a lock file in the temporary directory,
  `ptstate-engine-start-<uid>.lock`); a start that fails nevertheless is repeated as a failure of the
  infrastructure.
- The CLI brings skills of its own, which are available in every condition besides those of the guidelines.
