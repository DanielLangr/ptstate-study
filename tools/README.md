# Tools

Scripts that build the images, build and run the configurations of the matrix, check each run, and store the
results under `results/`. The host needs only a container engine and a POSIX shell; everything else runs in the
images (Python in `ptstate/py`).

| Script                     | Purpose                                                                       |
|----------------------------|-------------------------------------------------------------------------------|
| `build-toolchains.sh`      | Builds the base image and the toolchain images (`toolchains/`).               |
| `build-images.sh`          | Builds the helper images `ptstate/runtime` and `ptstate/py` (`images/`).      |
| `check-toolchain.sh`       | Compiles and runs the smoke test in a toolchain image; prints versions.       |
| `run-experiment.sh`        | Builds and runs one experiment, checks it, and stores the results.            |
| `run-all.sh`               | Runs all experiments from one clean commit, then the analysis.               |
| `matrix.py`                | Expands `matrix/<experiment>.yaml` into build and run scripts (format in its docstring). |
| `run-lib.sh`               | Runs one configuration in `ptstate/runtime` (sourced by the generated run script). |
| `check.py`                 | The checker: observations and criteria C1–C8 from the raw output (definitions in its docstring). |
| `recheck.sh`               | Re-derives `processed/` of a stored run from its `raw.tar.xz` after a change of the checker. |
| `meta.sh`                  | Writes `meta.yaml` of a run.                                                  |
| `engine.sh`                | Sourced by the other scripts; selects the container engine.                   |
| `host/bench-mode`          | Switches a machine into and out of a state suitable for time measurements.    |
| `tests/`                   | Controls of the checker (experiment E0) and the script that verifies them.    |

The container engine is taken from `CONTAINER_ENGINE` (`docker`, `podman`, or `wslc`); if it is not set, the
first one installed is used. With rootless Podman, the containers keep the user ID of the caller
(`--userns=keep-id`), so that they can write into the mounted directories; Podman then converts each image
once, at its first use.

## Benchmark mode

Time is measured only in E9. On a machine prepared for it, E9 runs in a *benchmark mode*: turbo off, the
`performance` governor at a fixed frequency, and the periodic maintenance timers of the system stopped.
`host/bench-mode` switches the mode (`on [HOURS]`, `off`, `status`; Intel CPUs with the `intel_pstate`
driver). The mode is not persistent: it switches itself off after the given time, and a reboot ends it.

Installation, once, by the administrator of the machine:

```bash
sudo install -o root -g root -m 0755 tools/host/bench-mode /usr/local/sbin/bench-mode
```

and a rule in `/etc/sudoers.d/` that lets the user who runs the experiments execute exactly this file:

```
<user> ALL=(root) NOPASSWD: /usr/local/sbin/bench-mode
```

The experiments use the mode if `BENCH_MODE` names the command:

```bash
BENCH_MODE="sudo -n /usr/local/sbin/bench-mode" tools/run-experiment.sh e9
```

The mode is switched on before the runs and off after them, also if they fail. Without `BENCH_MODE`, E9 runs
with a warning. Every `meta.yaml` records the frequency settings (`cpu_frequency`) and whether the run
switched the mode on (`benchmark_mode`).

## Running an experiment

```bash
tools/run-experiment.sh e1
```

The steps, each in a container:

1. `matrix.py` expands `matrix/e1.yaml` into `build/e1/` (scripts and `configs.json`).
2. Every artifact is built in the image of its toolchain, stage by stage; the repository is mounted read-only at
   `/study` and `build/` at `/build`. A failed build is recorded (`raw/build/<artifact>.log`); the configurations
   that need it are reported as `build_failed`, which is itself a result (e.g., a mechanism not supported by a
   compiler).
3. All configurations run in `ptstate/runtime` with the probe preloaded, each repeated natively and, if requested,
   once under valgrind.
4. `check.py` writes the tables in `processed/`, and the raw output is packed into `raw.tar.xz`.

## Checking the checker

```bash
tools/run-experiment.sh e0
```

followed by `tools/tests/check-controls.py results/e0/<run>` (in `ptstate/py`), which must report no mismatches.

## Output of a run

Each run of an experiment writes a new directory `results/<experiment>/<YYYY-MM-DD>-<machine>/`. The results
that the paper reports are in the repository
[ptstate-study-results](https://github.com/DanielLangr/ptstate-study-results); `tools/fetch-results.sh` fetches
them into `results/`, which must then hold no runs of one's own.

Layout: `<experiment>/<YYYY-MM-DD>-<machine>/` (a suffix `-2`, `-3`, ... for further runs on the same day), each
run containing:

- `meta.yaml` — run metadata (see below); `git.diff` if the working tree was not clean
- `matrix.yaml`, `configs.json` — the matrix and its expansion (exact build and run commands)
- `raw.tar.xz` — raw output: `raw/<config>/rep-<k>/` (`rep-vg` for valgrind) with `events.jsonl`, `stdout`,
  `stderr`, `exit.json`, `valgrind.xml`; `raw/build/` with the build commands, logs, and statuses
- `processed/` — tables produced by `tools/check.py`:
  - `runs.csv` — one row per run: exit status, thread counts, event counts, criteria C1–C8
  - `threads.csv` — one row per OS thread of each run: category (`main`, `ended`, `alive`), creator
  - `api.csv` — one row per API-level thread of each run: OS thread, whether that OS thread was reused
  - `objects.csv` — one row per run, object, and thread category: constructions, destructions, uses
  - `verdicts.csv` — one row per configuration: criteria aggregated over the runs (`pass`, `fail`, `mixed`,
    `NA`), stability, valgrind summary
  - `measurements.csv` — only for benchmarks (E9): the table that each run (process, column `rep`) printed
    (kind of measurement, threads, repetition, nanoseconds per call, placement of the scratch buffer, seed of
    the random shifts of the heap and of the stack), with the configuration and its factors

Results are never edited by hand; they are produced only by the scripts in `tools/`. A rerun is a new directory.

E10 (the evaluation of the guidelines with coding agents) has another layout, which
[agent-eval/harness/README.md](../agent-eval/harness/README.md) describes.

### `meta.yaml` template

```yaml
experiment: <name>
date: YYYY-MM-DD
machine: <hostname>
git_commit: <hash of this repository>
cpu: <model, sockets x cores x threads>
cpu_frequency: <frequency driver, governor, turbo, SMT; "not available" if the system does not show them>
benchmark_mode: <true if the run switched the benchmark mode of the machine on (tools/host/)>
memory: <size>
os: <distribution, kernel>
container_engine: <name version>
container_host: <kernel, CPUs, memory as seen inside the containers>
images:
  - name: <image>
    id: <sha256 image ID>
command: <exact command used>
notes: <anything else>
```
