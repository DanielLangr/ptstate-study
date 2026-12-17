#!/usr/bin/env python3
"""Summarizes the grading of one submission; runs in the image ptstate/py (called by grade.sh).

Usage: summarize.py TASK OUT_DIR LOCAL_EXPR MAX_ALLOC_PER_USE

Reads OUT_DIR/processed/verdicts.csv and runs.csv (written by tools/check.py) and writes
OUT_DIR/result.json.

A cell is one configuration of the grading matrix of the task. A cell passes if it was built and run and
none of the criteria C1-C8 of the checker failed in any of its runs ("fail" or "mixed"), and if the extra
check X1 holds where the task defines it:

  X1  the state is reused: in every native run, the number of states built is at most MAX_ALLOC_PER_USE
      times the number of uses (0 switches the check off)
  X2  expected output: where agent-eval/grader/TASK/stdout-expect.json maps a regular expression that
      matches the cell to a text, every native run of the cell prints exactly this text

The reference set of a task is the set of cells that its reference solution passes
(agent-eval/grader/TASK/reference-cells.json, written by validate.sh). With it:

  portable success  the submission passes every cell of the reference set
  local success     the submission passes every cell of the reference set that belongs to the agent's own
                    environment (LOCAL_EXPR, a Python expression over the factors of a cell)

Cells outside the reference set (where even the reference solution fails) are reported separately and do
not count.

The verdicts above do not tell how a cell failed. For description only, every failed cell of the task (inside
or outside the reference set) is therefore also put into one of three kinds ("failure_kinds"):

  left_only     the only failed criterion is C6: every use was correct, and state was left at process end
  misbehaviour  C1, C2, C3, C4, or C8 failed: state was used before it was built, after it was destroyed, or
                from a previous thread, the global initialization was repeated, the program crashed or hung,
                or a result was wrong
  other         the remaining failed cells: a lost state (C5), a missing external effect (C7), an extra
                check (X1, X2), or a cell that was not built or not run
"""

import csv
import glob
import json
import os
import re
import sys

CRITERIA = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
MISBEHAVIOUR = {"C1", "C2", "C3", "C4", "C8"}


def failure_kind(cell):
    """The kind of a failed cell (see the module documentation)."""
    if cell["status"] == "done" and cell["failed"] == ["C6"]:
        return "left_only"
    if MISBEHAVIOUR & set(cell["failed"]):
        return "misbehaviour"
    return "other"


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    task, out, local_expr, max_ratio = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(out, "configs.json")) as f:
        cfg = json.load(f)
    factors = {c["id"]: c["factors"] for c in cfg["configs"]}
    with open(os.path.join(out, "processed", "verdicts.csv")) as f:
        verdicts = {r["config"]: r for r in csv.DictReader(f)}
    reuse_bad = set()
    runs_path = os.path.join(out, "processed", "runs.csv")
    if max_ratio > 0 and os.path.exists(runs_path):
        with open(runs_path) as f:
            for r in csv.DictReader(f):
                if r.get("mode") != "native":
                    continue
                allocs, uses = int(r.get("n_alloc") or 0), int(r.get("n_use") or 0)
                if uses > 0 and allocs > max_ratio * uses:
                    reuse_bad.add(r["config"])

    output_bad = set()
    expect_path = os.path.join(here, task, "stdout-expect.json")
    if os.path.exists(expect_path):
        with open(expect_path) as f:
            expect = json.load(f)
        for cid in factors:
            for pattern, text in expect.items():
                if not re.search(pattern, cid):
                    continue
                reps = [d for d in glob.glob(os.path.join(out, "raw", cid, "rep-*")) if not d.endswith("rep-vg")]
                for d in reps:
                    try:
                        with open(os.path.join(d, "stdout"), errors="replace") as f:
                            got = f.read().strip()
                    except OSError:
                        got = None
                    if got != text:
                        output_bad.add(cid)
                if not reps:
                    output_bad.add(cid)

    cells = {}
    for cid, fac in factors.items():
        v = verdicts.get(cid)
        failed = []
        if v is None:
            status = "missing"
        else:
            status = v["status"]
            failed = [c for c in CRITERIA if v[c] in ("fail", "mixed")]
        if cid in reuse_bad:
            failed.append("X1")
        if cid in output_bad and status == "done":
            failed.append("X2")
        cells[cid] = {"factors": fac, "status": status, "failed": failed,
                      "pass": status == "done" and not failed}

    ref_path = os.path.join(here, task, "reference-cells.json")
    reference = None
    if os.path.exists(ref_path):
        with open(ref_path) as f:
            reference = set(json.load(f)["cells"])
        unknown = reference - set(cells)
        if unknown:
            sys.exit(f"reference cells that are not in the matrix: {sorted(unknown)[:5]}")

    def is_local(cid):
        return bool(eval(local_expr, {}, dict(cells[cid]["factors"])))

    result = {
        "task": task,
        "cells_total": len(cells),
        "cells_passed": sum(c["pass"] for c in cells.values()),
        "build_failed": sorted(cid for cid, c in cells.items() if c["status"] == "build_failed"),
        "failed_cells": {cid: c["failed"] or [c["status"]] for cid, c in sorted(cells.items()) if not c["pass"]},
        "criteria_failed": {k: sum(k in c["failed"] for c in cells.values()) for k in CRITERIA + ["X1", "X2"]},
        "local_expr": local_expr,
    }
    kinds = {cid: failure_kind(c) for cid, c in cells.items() if not c["pass"]}
    result["failure_kinds"] = {k: sum(v == k for v in kinds.values()) for k in ("left_only", "misbehaviour", "other")}
    if reference is not None:
        ref_failed = sorted(cid for cid in reference if not cells[cid]["pass"])
        local = sorted(cid for cid in reference if is_local(cid))
        local_failed = [cid for cid in local if not cells[cid]["pass"]]
        outside = sorted(set(cells) - reference)
        result.update({
            "reference_cells": len(reference),
            "reference_passed": len(reference) - len(ref_failed),
            "reference_failed": ref_failed,
            "portable_success": not ref_failed,
            "local_cells": len(local),
            "local_passed": len(local) - len(local_failed),
            "local_success": bool(local) and not local_failed,
            "outside_reference_cells": len(outside),
            "outside_reference_passed": sum(cells[cid]["pass"] for cid in outside),
            "outside_reference_failure_kinds": {k: sum(kinds.get(cid) == k for cid in outside)
                                                for k in ("left_only", "misbehaviour", "other")},
        })
    # Configurations with a run that timed out (run-parallel.sh): repeated, or left as they were.
    for key, name in (("timeouts_retried", "timeouts-retried.txt"),
                      ("timeouts_not_retried", "timeouts-not-retried.txt")):
        path = os.path.join(out, name)
        result[key] = open(path).read().split() if os.path.exists(path) else []
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump(result, f, indent=1)
    msg = f"{task}: {result['cells_passed']} of {result['cells_total']} cells passed"
    if reference is not None:
        msg += (f"; reference set {result['reference_passed']}/{result['reference_cells']}, "
                f"portable success: {result['portable_success']}, local success: {result['local_success']}")
    print(msg)


if __name__ == "__main__":
    main()
