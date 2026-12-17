#!/usr/bin/env python3
"""Validation of a grader: compares the grading of variants of a task with expectations, which may be the
results of an experiment of the study. Runs in ptstate/py.

Usage: compare.py VALIDATION_DIR REFERENCE_VERDICTS_CSV KEY CHECK...

VALIDATION_DIR/<variant>/processed/verdicts.csv is the grading of a variant. REFERENCE_VERDICTS_CSV is the
table of verdicts of an experiment ("-" if no check needs one), and KEY lists the factors that identify a
cell in both tables ("scen,form,tc"). A CHECK has the form

    VARIANT|SELECTION|EXPECTED[|UNSTABLE]

SELECTION restricts the cells of the variant by factors ("proto=old,calls=naive"; empty: all cells).
EXPECTED is one of

    PASS         every selected cell must pass
    FAIL         every selected cell must fail
    a selection  of rows of the reference table ("strat=explicit,proto=boundary,ext=0"): every selected
                 cell must exist there and have the same verdict (a task may leave out cells of the
                 experiment)

UNSTABLE selects cells whose verdict is known to change from run to run (a variant with a data race); a
different verdict of such a cell is printed but does not count.

Only the criteria of the checker (C1-C8) and failed builds count here; the extra checks of summarize.py
are not part of verdicts.csv. Prints one line per check and every cell whose verdict (pass or fail)
differs, and, for information, the cells where only the set of failed criteria differs. Exit status 1 if a
verdict differs.
"""

import csv
import sys

CRITERIA = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]


def failed(row):
    if row["status"] != "done":
        return (row["status"],)
    return tuple(c for c in CRITERIA if row[c] in ("fail", "mixed"))


def selection(text):
    return dict(kv.split("=", 1) for kv in text.split(",") if kv)


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    vdir, ref_path, key, checks = sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4:]
    ref_rows = []
    if ref_path != "-":
        with open(ref_path) as f:
            ref_rows = list(csv.DictReader(f))
    bad = 0
    for check in checks:
        variant, sel_text, expected, *rest = check.split("|")
        sel = selection(sel_text)
        unstable = selection(rest[0]) if rest and rest[0] else None
        ours, loose = {}, set()
        with open(f"{vdir}/{variant}/processed/verdicts.csv") as f:
            for r in csv.DictReader(f):
                if all(r.get(k) == v for k, v in sel.items()):
                    # Against a table of an experiment, a cell is named by the key; else by its identifier.
                    by_key = expected not in ("PASS", "FAIL") and all(k in r for k in key)
                    cell = tuple(r[k] for k in key) if by_key else (r["config"],)
                    ours[cell] = failed(r)
                    if unstable is not None and all(r.get(k) == v for k, v in unstable.items()):
                        loose.add(cell)
        if not ours:
            sys.exit(f"{check}: no cells selected")
        if expected == "FAIL":
            ref = {k: ("fail",) for k in ours}
        elif expected == "PASS":
            ref = {k: () for k in ours}
        else:
            rsel = selection(expected)
            ref = {tuple(r[k] for k in key): failed(r) for r in ref_rows
                   if all(r.get(k) == v for k, v in rsel.items())}
            missing = set(ours) - set(ref)
            if missing:
                sys.exit(f"{check}: {len(missing)} of the selected cells do not exist in the reference table")
            ref = {k: ref[k] for k in ours}
        vd = [k for k in sorted(ours) if bool(ref[k]) != bool(ours[k])]
        cd = [k for k in sorted(ours) if bool(ref[k]) == bool(ours[k]) and ref[k] != ours[k]
              and expected not in ("PASS", "FAIL")]
        bad += sum(k not in loose for k in vd)
        print(f"{variant} [{sel_text or 'all'}] vs {expected}: {len(ours)} cells; failing: expected "
              f"{sum(bool(v) for v in ref.values())}, graded {sum(bool(v) for v in ours.values())}; "
              f"verdict differs in {len(vd)}, only the criteria in {len(cd)}")
        for k in vd:
            print(f"  {'unstable' if k in loose else 'VERDICT'} {'.'.join(k)}: expected {'/'.join(ref[k]) or 'pass'}, graded {'/'.join(ours[k]) or 'pass'}")
        for k in cd:
            print(f"  criteria {'.'.join(k)}: expected {'/'.join(ref[k])}, graded {'/'.join(ours[k])}")
    print("validation:", "FAILED" if bad else "passed", f"({bad} cells with a different verdict)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
