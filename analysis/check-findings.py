#!/usr/bin/env python3
"""Checks that every finding in analysis/findings.yaml still holds in the tables of analysis/out/ and,
for every other machine with a complete run of every experiment, in the tables of analysis/out-<machine>/.

Usage: analysis/check-findings.py      (in the image ptstate/py; analysis/make.sh runs it last)

A finding has an identifier, the experiment, a one-sentence statement, and a list of evidence items.
An evidence item names a table in analysis/out/ and selects rows of it,

  table: e5_cells.csv
  where: {strat: omp_single, scen: [omp_seq, omp_nested]}   # column: value or list of values
  row: "surplus threads terminated when a team shrinks"     # or: the value of the first column

and states what must hold for every selected row (at least one row must be selected):

  expect: {C3: fail}               # column: value or list of allowed values
  contains: {failed: C6}           # column: text that the value must contain
  lacks: {failed: C1}              # column: text that the value must not contain
  below: {ratio_to_arg: 1.1}       # column: number that the value must be less than
  above: {median: 3.0}             # column: number that the value must be greater than
  rows: 21                         # optional: the exact number of selected rows

All values are compared as text ("1.0" and "1" are the same). For "below" and "above", a value that is a
range over the repetitions ("0-5") must satisfy the condition with both ends.

A finding must hold on every machine. A finding or an evidence item that is specific to some machines
(measured times; outcomes of a race that a machine never or always shows) names them,

  machines: [fitdlhp]

and is skipped on the others. Exit status 1 if a finding does not hold on a machine.
"""

import csv
import os
import sys

import yaml

from common import machines

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "out"


def norm(v):
    v = "" if v is None else str(v)
    return v[:-2] if v.endswith(".0") and v[:-2].lstrip("-").isdigit() else v


def as_list(v):
    return [norm(x) for x in (v if isinstance(v, list) else [v])]


tables = {}


def table(name):
    if (OUT, name) not in tables:
        with open(os.path.join(HERE, OUT, name), newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            tables[OUT, name] = (header, [dict(zip(header, r)) for r in reader])
    return tables[OUT, name]


def ends(v):
    """Both ends of a value that may be a range over the repetitions ("3" or "0-5")."""
    lo, sep, hi = v.partition("-") if not v.startswith("-") else (v, "", "")
    return [float(lo), float(hi)] if sep else [float(v)]


def check(item):
    """Returns a list of problems of one evidence item."""
    try:
        header, rows = table(item["table"])
    except FileNotFoundError:
        return [f"{item['table']}: no such table"]
    for col in [*item.get("where", {}), *item.get("expect", {}), *item.get("contains", {}), *item.get("lacks", {}),
                *item.get("below", {}), *item.get("above", {})]:
        if col not in header:
            return [f"{item['table']}: no column {col!r}"]
    sel = rows
    if "row" in item:
        sel = [r for r in sel if norm(r[header[0]]) in as_list(item["row"])]
    for col, val in item.get("where", {}).items():
        sel = [r for r in sel if norm(r[col]) in as_list(val)]
    what = f"{item['table']} {item.get('row', '')}{item.get('where', '')}"
    if not sel:
        return [f"{what}: no rows selected"]
    problems = []
    if "rows" in item and len(sel) != item["rows"]:
        problems.append(f"{what}: {len(sel)} rows selected, expected {item['rows']}")
    for r in sel:
        key = r[header[0]]
        for col, val in item.get("expect", {}).items():
            if norm(r[col]) not in as_list(val):
                problems.append(f"{what}: {key}: {col} is {r[col]!r}, expected {val!r}")
        for col, val in item.get("contains", {}).items():
            if not all(x in r[col] for x in as_list(val)):
                problems.append(f"{what}: {key}: {col} is {r[col]!r}, expected to contain {val!r}")
        for col, val in item.get("lacks", {}).items():
            if any(x in r[col] for x in as_list(val)):
                problems.append(f"{what}: {key}: {col} is {r[col]!r}, expected not to contain {val!r}")
        for kind, ok in [("below", lambda x, y: x < y), ("above", lambda x, y: x > y)]:
            for col, val in item.get(kind, {}).items():
                try:
                    good = all(ok(x, float(val)) for x in ends(r[col]))
                except ValueError:
                    good = False
                if not good:
                    problems.append(f"{what}: {key}: {col} is {r[col]!r}, expected {kind} {val}")
    return problems


def main():
    global OUT
    with open(os.path.join(HERE, "findings.yaml")) as f:
        findings = yaml.safe_load(f)
    ids = [x["id"] for x in findings]
    if len(set(ids)) != len(ids):
        sys.exit("duplicate finding identifiers")
    names = machines()
    failed_any = 0
    for n, machine in enumerate(names):
        OUT = "out" if n == 0 else f"out-{machine}"
        failed = skipped = 0
        for x in findings:
            items = [item for item in x["evidence"] if machine in item.get("machines", x.get("machines", [machine]))]
            if not items:
                skipped += 1
                continue
            problems = [p for item in items for p in check(item)]
            if problems:
                failed += 1
                print(f"{x['id']} DOES NOT HOLD on {machine}: {x['statement']}")
                for p in problems[:8]:
                    print(f"    {p}")
                if len(problems) > 8:
                    print(f"    ... and {len(problems) - 8} more")
        print(f"{machine}: {len(findings) - skipped} findings checked, {failed} do not hold"
              + (f" ({skipped} are specific to other machines)" if skipped else ""))
        failed_any += failed
    sys.exit(1 if failed_any else 0)


if __name__ == "__main__":
    main()
