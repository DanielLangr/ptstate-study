#!/usr/bin/env python3
"""Expands the matrix of an experiment into build and run scripts.

Usage: tools/matrix.py MATRIX.yaml BUILD_DIR

Runs in the ptstate/py image (tools/run-experiment.sh calls it). It writes into BUILD_DIR:

  configs.json              the expanded configurations (ID, factors, environment, command, artifacts)
  build-<stage>-<tc>.sh     one build script per stage and toolchain; it runs in the image ptstate/<tc>
  run.sh                    the run script; it runs in the image ptstate/runtime

Matrix format (YAML):

  experiment: e1                 # name, also the directory under results/
  repetitions: 5                 # native runs per configuration
  valgrind: true                 # one additional run under valgrind per configuration
  timeout: 60                    # seconds per run
  vars:                          # lists that "for" can refer to as "$name"
    toolchains: [gcc-15, clang-22, icx-2026.2]
  artifacts:                     # things to build (programs, libraries)
    - name: "omp-{tc}"           # unique name after substitution
      for: {tc: $toolchains}     # Cartesian product of the listed factors
      toolchain: "{tc}"          # image in which it is built
      stage: 1                   # artifacts of lower stages are built first (default 1)
      out: "bin/omp-{tc}"        # output path relative to the build directory
      cmd: "$CXX ... {PROBE} {S}/programs/e1/omp.cpp -o {out}"
  configs:                       # things to run
    - id: "omp.{scenario}.tc={tc}"
      for: {tc: $toolchains, scenario: [regions, nested]}
      where: "scenario != 'nested' or tc != 'gcc-15'"   # optional filter (Python expression)
      needs: ["omp-{tc}"]        # artifacts; {A0}, {A1}, ... are their output paths
      toolchains: ["{tc}"]       # toolchains whose run-time libraries are needed
      env: {OMP_WAIT_POLICY: "{wait}"}    # a value "" or "default" means "not set"
      run: "{A0} {scenario}"
      labels: {family: omp}      # extra factor columns (the "for" factors are recorded anyway)

Placeholders: factor names, {out} (artifacts), {A0}..., {S} (sources, /study), {B} (build directory of
the experiment), {PROBE} (compiler options for the probe), {PROBE_C} (the same for C). Shell variables
such as $CXX, $CC, and $OPENMP_FLAGS are expanded by the shell of the toolchain image.
"""

import itertools
import json
import os
import re
import shlex
import sys

import yaml

SRC = "/study"
PROBE_DIR = "/build/probe"
PROBE_RUNTIME = "/opt/study/probe"
# --no-as-needed: the position of {PROBE} on the command line does not matter.
PROBE = (f"-I{SRC}/probe -L{PROBE_DIR} -Wl,--no-as-needed -lprobe -Wl,--as-needed "
         f"-Wl,-rpath,{PROBE_RUNTIME}")
INTEL = "icx-2026.2"

_placeholder = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def subst(text, values):
    """Replaces {name} for the names in values; other braces are left alone. Repeats until stable."""
    if not isinstance(text, str):
        return text
    for _ in range(10):
        new = _placeholder.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), text)
        if new == text:
            break
        text = new
    return text


def expand_for(spec, variables):
    """Cartesian product of the 'for' factors of an entry, as a list of dicts."""
    fors = spec.get("for", {}) or {}
    names, levels = [], []
    for name, values in fors.items():
        if isinstance(values, str) and values.startswith("$"):
            values = variables[values[1:]]
        if not isinstance(values, list):
            values = [values]
        names.append(name)
        levels.append(values)
    for combo in itertools.product(*levels):
        yield dict(zip(names, combo))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    matrix_path, build_dir = sys.argv[1], sys.argv[2]
    with open(matrix_path) as f:
        m = yaml.safe_load(f)
    exp = m["experiment"]
    variables = m.get("vars", {}) or {}
    bdir = f"/build/{exp}"
    common = {"S": SRC, "B": bdir, "PROBE": PROBE, "PROBE_C": PROBE}

    artifacts = {}
    for spec in m.get("artifacts", []) or []:
        for f in expand_for(spec, variables):
            values = {**common, **f}
            if "where" in spec and not eval(spec["where"], {}, dict(f)):
                continue
            name = subst(spec["name"], values)
            out = f"{bdir}/{subst(spec['out'], values)}"
            values["out"] = out
            if name in artifacts:
                sys.exit(f"duplicate artifact: {name}")
            artifacts[name] = {
                "name": name,
                "toolchain": subst(spec["toolchain"], values),
                "stage": int(spec.get("stage", 1)),
                "out": out,
                "cmd": subst(spec["cmd"], values).strip(),
            }

    configs = []
    seen = set()
    for spec in m.get("configs", []) or []:
        for f in expand_for(spec, variables):
            if "where" in spec and not eval(spec["where"], {}, dict(f)):
                continue
            values = {**common, **f}
            needs = [subst(n, values) for n in spec.get("needs", []) or []]
            for n in needs:
                if n not in artifacts:
                    sys.exit(f"unknown artifact {n} needed by {spec['id']}")
            for i, n in enumerate(needs):
                values[f"A{i}"] = artifacts[n]["out"]
            cid = f"{exp}.{subst(spec['id'], values)}"
            if cid in seen:
                sys.exit(f"duplicate configuration: {cid}")
            seen.add(cid)
            labels = {k: subst(v, values) for k, v in (spec.get("labels", {}) or {}).items()}
            env = {k: subst(str(v), values) for k, v in (spec.get("env", {}) or {}).items()}
            configs.append({
                "id": cid,
                "factors": {**{k: str(v) for k, v in f.items()}, **labels},
                "needs": needs,
                "toolchains": [subst(t, values) for t in spec.get("toolchains", []) or []],
                "env": {k: v for k, v in env.items() if v not in ("", "default")},
                "run": subst(spec["run"], values).strip(),
                "repetitions": int(spec.get("repetitions", m.get("repetitions", 5))),
                "valgrind": bool(spec.get("valgrind", m.get("valgrind", True))),
                "timeout": int(spec.get("timeout", m.get("timeout", 60))),
            })

    os.makedirs(build_dir, exist_ok=True)
    with open(os.path.join(build_dir, "configs.json"), "w") as f:
        json.dump({"experiment": exp, "artifacts": list(artifacts.values()), "configs": configs}, f, indent=1)

    # Build scripts: one per (stage, toolchain). A failed build is recorded, not fatal: the
    # configurations that need the artifact are reported as "build_failed".
    groups = {}
    for a in artifacts.values():
        groups.setdefault((a["stage"], a["toolchain"]), []).append(a)
    for old in os.listdir(build_dir):
        if old.startswith("build-") and old.endswith(".sh"):
            os.remove(os.path.join(build_dir, old))
    for (stage, tc), items in sorted(groups.items()):
        lines = ["#!/bin/sh", f"# Generated by tools/matrix.py from {os.path.basename(matrix_path)}.",
                 f"# Stage {stage}, toolchain {tc}; runs in the image ptstate/{tc}.", "",
                 f"mkdir -p {bdir}/status", ""]
        for a in items:
            st = f"{bdir}/status/{a['name']}"
            lines += [
                f"mkdir -p {shlex.quote(os.path.dirname(a['out']))}",
                f"printf '%s\\n' {shlex.quote(a['cmd'])} > {st}.cmd",
                f"if ( set -x; {a['cmd']} ) > {st}.log 2>&1; then echo ok > {st}.status; "
                f"else echo failed > {st}.status; echo 'build failed: {a['name']}' >&2; fi",
            ]
        with open(os.path.join(build_dir, f"build-{stage}-{tc}.sh"), "w") as f:
            f.write("\n".join(lines) + "\n")

    # Run script: runs every configuration in the runtime image and writes into $1 (results directory).
    lines = ["#!/bin/sh", f"# Generated by tools/matrix.py from {os.path.basename(matrix_path)}.",
             "# Runs in the image ptstate/runtime: sh run.sh OUT_DIR [ID_FILTER]", "",
             'out=$1; filter=${2:-}', 'mkdir -p "$out/raw"', ". /study/tools/run-lib.sh", ""]
    for c in configs:
        ldpath = "/opt/study/probe"
        if INTEL in c["toolchains"]:
            ldpath = "$INTEL_LD_LIBRARY_PATH:" + ldpath
        env = " ".join(f"{k}={shlex.quote(v)}" for k, v in sorted(c["env"].items()))
        needs = " ".join(f"{bdir}/status/{n}.status" for n in c["needs"])
        lines.append(
            f"run_config {shlex.quote(c['id'])} {c['repetitions']} {int(c['valgrind'])} {c['timeout']} "
            f"\"{ldpath}\" {shlex.quote(env)} {shlex.quote(needs)} {shlex.quote(c['run'])}")
    with open(os.path.join(build_dir, "run.sh"), "w") as f:
        f.write("\n".join(lines) + "\n")

    print(f"{exp}: {len(artifacts)} artifacts, {len(configs)} configurations, "
          f"{sum(c['repetitions'] + c['valgrind'] for c in configs)} runs")


if __name__ == "__main__":
    main()
