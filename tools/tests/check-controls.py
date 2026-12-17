#!/usr/bin/env python3
"""Compares the verdicts of the E0 controls with the expected ones.

Usage: tools/tests/check-controls.py RESULTS_DIR   (a run of matrix/e0.yaml)

Exit status 0 if every control is classified as expected: the criteria listed for its scenario fail
(in all runs), and all other criteria pass or are NA.
"""

import csv
import os
import sys

EXPECTED_FAIL = {
    "good": set(),
    "leak": {"C5", "C6"},
    "double_global": {"C2"},
    "uninit": {"C1"},
    "crash": {"C3"},
    "crash_at_exit": {"C3"},
    "hang": {"C3"},
    "wrong": {"C4"},
    "unflushed": {"C7"},
    "flushed": set(),
    "stale": {"C8"},
    "alive": {"C6"},
}
CRITERIA = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]


def main():
    path = os.path.join(sys.argv[1], "processed", "verdicts.csv")
    bad = 0
    n = 0
    with open(path) as f:
        for v in csv.DictReader(f):
            n += 1
            fail = EXPECTED_FAIL[v["expect"]]
            for c in CRITERIA:
                want = "fail" if c in fail else ("pass", "NA")
                ok = v[c] == want if isinstance(want, str) else v[c] in want
                if not ok:
                    bad += 1
                    print(f"MISMATCH {v['config']}: {c} is {v[c]}, expected {want}")
    print(f"{n} controls, {bad} mismatches")
    sys.exit(1 if bad or n == 0 else 0)


if __name__ == "__main__":
    main()
