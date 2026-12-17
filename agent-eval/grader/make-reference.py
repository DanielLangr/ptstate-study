#!/usr/bin/env python3
"""Writes the reference set of a task from the grading of its reference solution; runs in ptstate/py.

Usage: make-reference.py RESULT_JSON CONFIGS_JSON REFERENCE_CELLS_JSON

The reference set is the set of cells that the reference solution passes (see summarize.py).
"""

import json
import sys


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    with open(sys.argv[1]) as f:
        result = json.load(f)
    with open(sys.argv[2]) as f:
        ids = [c["id"] for c in json.load(f)["configs"]]
    failed = result["failed_cells"]
    cells = [cid for cid in ids if cid not in failed]
    # The criteria that a cell outside the set fails can differ from run to run (a use of released state
    # may or may not crash): a file with the same set is left as it is.
    try:
        with open(sys.argv[3]) as f:
            if json.load(f).get("cells") == cells:
                print(f"{result['task']}: reference set of {len(cells)} cells; the reference fails "
                      f"{len(failed)} cells (the set is unchanged, the file is kept)")
                return
    except (OSError, json.JSONDecodeError):
        pass
    with open(sys.argv[3], "w") as f:
        json.dump({"task": result["task"], "cells": cells,
                   "not_passed_by_reference": {cid: failed[cid] for cid in ids if cid in failed}}, f, indent=1)
        f.write("\n")
    print(f"{result['task']}: reference set of {len(cells)} cells; the reference fails {len(failed)} cells")


if __name__ == "__main__":
    main()
