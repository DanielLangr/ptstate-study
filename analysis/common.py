"""Helpers shared by the analysis scripts (run in the image ptstate/py from the root of the repository)."""

import glob
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPERIMENTS = ["e1", "e2", "e3", "e4", "e5", "e6", "e7", "e8", "e9"]
# The primary machine: the tables and figures in out/ (the numbers of the paper) come from its newest runs.
# ANALYSIS_PRIMARY names another one.
PRIMARY = os.environ.get("ANALYSIS_PRIMARY", "") or "fitdlhp"
# With ANALYSIS_MACHINE set, the scripts use the newest runs of that machine and write into out-<machine>/
# (make.sh does this for every machine other than the primary one, to check the findings there, too).
MACHINE = os.environ.get("ANALYSIS_MACHINE", "")
OUT = os.path.join(ROOT, "analysis", f"out-{MACHINE}" if MACHINE else "out")
TOOLCHAINS = ["gcc-15", "clang-22", "icx-2026.2"]
OMP_RUNTIME = {"gcc-15": "libgomp", "clang-22": "libomp", "icx-2026.2": "libiomp5"}


def meta_field(run, field):
    for line in open(os.path.join(run, "meta.yaml")):
        if line.startswith(field + ": "):
            return line[len(field) + 2:].strip()
    return ""


def complete_runs(experiment, machine=""):
    """Directories of the complete (not partial) runs of an experiment, optionally of one machine only."""
    runs = []
    for d in sorted(glob.glob(os.path.join(ROOT, "results", experiment, "*"))):
        if os.path.exists(os.path.join(d, "meta.yaml")) and meta_field(d, "partial") == "false":
            if not machine or meta_field(d, "machine") == machine:
                runs.append(d)
    return runs


def latest_run(experiment, machine=MACHINE or PRIMARY):
    """Directory of the newest complete run of an experiment on the machine ANALYSIS_MACHINE or, if it is
    not set, on the primary machine."""
    runs = complete_runs(experiment, machine)
    if not runs:
        raise SystemExit(f"no complete run of {experiment}" + (f" on {machine}" if machine else ""))
    return max(runs, key=lambda d: meta_field(d, "time")[:20])


def machines():
    """The primary machine followed by the other machines that have a complete run of every experiment."""
    for e in EXPERIMENTS:
        latest_run(e, PRIMARY)  # stops if the primary machine has no complete run of an experiment
    names = {meta_field(d, "machine") for e in EXPERIMENTS for d in complete_runs(e)}
    others = sorted(m for m in names - {PRIMARY} if all(complete_runs(e, m) for e in EXPERIMENTS))
    return [PRIMARY] + others


def load(experiment, table):
    return pd.read_csv(os.path.join(latest_run(experiment), "processed", f"{table}.csv"), low_memory=False)


def tex_escape(text):
    text = str(text)
    for a, b in [("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\^{}")]:
        text = text.replace(a, b)
    return text


def to_latex(df):
    """A booktabs tabular of a data frame (index as the first column), without other dependencies."""
    cols = "l" + "l" * len(df.columns)
    lines = [rf"\begin{{tabular}}{{@{{}}{cols}@{{}}}}", r"\toprule",
             " & ".join([tex_escape(df.index.name or "")] + [tex_escape(c) for c in df.columns]) + r" \\",
             r"\midrule"]
    for idx, row in df.iterrows():
        lines.append(" & ".join([tex_escape(idx)] + [tex_escape(v) for v in row]) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def save(df, name, latex=True):
    os.makedirs(OUT, exist_ok=True)
    df.to_csv(os.path.join(OUT, f"{name}.csv"))
    if latex:
        with open(os.path.join(OUT, f"{name}.tex"), "w") as f:
            f.write(to_latex(df))
    return df
