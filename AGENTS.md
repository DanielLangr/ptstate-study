# Instructions for coding agents

This repository holds a reproducible experimental study of per-thread state in C++ (see `README.md`).
Reproducibility comes first: anyone must be able to rebuild and rerun everything from this repository alone.

## Rules

- **No toolchains on the host.** Compilers, OpenMP runtimes, oneTBB, etc. are never installed on the host. Each
  toolchain is a container image defined by a Dockerfile in `toolchains/`, with pinned versions (base images by
  digest, packages by version). The Dockerfiles must work with Docker, Podman, and `wslc`.
- **Configurations from the matrix.** A configuration combines a library variant and a program variant, possibly
  built with different toolchains, in one process. It is defined in `matrix/<experiment>.yaml`; each artifact is
  built in the image of its toolchain, and all configurations run in `ptstate/runtime`, which has the run-time
  libraries of all toolchains (see `images/`). All images derive from one pinned base for binary compatibility.
  Never build or run experiment code outside these images; use `tools/run-experiment.sh`.
- **Linux only.** Windows and macOS are out of scope.
- **Results are never edited by hand.** They are produced only by the scripts in `tools/` and stored under
  `results/<experiment>/<YYYY-MM-DD>-<machine>/` with a `meta.yaml` (see `tools/README.md`, "Output of a
  run"). Tables and figures are produced only by the scripts in `analysis/`.
- **Report events through the probe.** Library variants and program scenarios report per-thread events only
  through the header in `probe/`, so that one checker can judge all configurations.
- **Synthetic code only.** The library variants and program scenarios are written for this study and reduced to
  the per-thread state under test. No third-party library is used, apart from the compilers and threading
  runtimes under study, which come from the toolchain images.
- **Self-contained.** Do not refer to files or repositories that are not public.
