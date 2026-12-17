#!/usr/bin/env python3
"""Checks the runs of an experiment: derives observations and verdicts from the raw output.

Usage: tools/check.py RESULTS_DIR

Reads RESULTS_DIR/configs.json and RESULTS_DIR/raw/<config>/rep-*/ (events.jsonl, exit.json, stdout,
valgrind.xml)
and writes into RESULTS_DIR/processed/:

  runs.csv       one row per run: exit status, thread counts, event counts, criteria C1-C8; for the
                 experiment-specific events "x_...": n_<event> and sum_<event> (numeric values) or
                 text_<event> (distinct text values, joined with " | ")
  threads.csv    one row per OS thread of each run: category, creator, API-level threads served
  api.csv        one row per API-level thread of each run: OS thread, whether the OS thread was reused
  objects.csv    one row per (run, object name, thread category): construction, destruction, use counts
  verdicts.csv   one row per configuration: criteria aggregated over the runs
  measurements.csv   only if runs print a CSV table on their standard output (the benchmarks of E9): its
                 rows, with the configuration, its factors, and the run

Thread categories (threads.csv, api.csv, objects.csv): "main"; "ended" (start routine returned before
main() returned); "exit" (start routine returned after main() returned, i.e. the runtime terminated the
thread during process exit); "alive" (still running when the process ended); "unknown".

This is the only place where the criteria are defined (see probe/README.md for the events):

  C1  no use of uninitialized per-thread state         (no "use_uninit" event)
  C2  no repeated global initialization               (no "global_init" of an object while an earlier
                                                        one is still alive, i.e. not ended by
                                                        "global_fini" of the same object)
  C3  no crash, abort, hang, or invalid memory access  (exit status 0, no signal, no timeout; in the
                                                        valgrind run also no memory error)
  C4  correct results                                  (no "check_fail" event)
  C5  no per-thread object lost                        (every "alloc" on a thread that ended, before or
                                                        during process exit, has a "free"; in the valgrind run, no
                                                        definitely or indirectly lost block allocated
                                                        by the study's code)
  C6  no per-thread object left at process end         (every "alloc" has a "free", possibly in a thread
                                                        that its runtime terminates during process exit)
  C7  external-effect finalization for every object    (every "alloc" of an object whose name ends with
                                                        "+ext" has a "flush" with the same address)
  C8  no stale state from a previous API-level thread  (no "stale" event)

A criterion is NA if the run gives no evidence for it (e.g., C5-C7 without "alloc" events, C7 without
objects with external effects). C3 also fails if the process did not reach "process_end" (it was
killed or called _exit).
"""

import csv
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

CRITERIA = ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
EVENT_KINDS = ["ctor", "dtor", "init", "fini", "alloc", "free", "use", "use_uninit", "global_init",
               "global_fini", "flush", "finalize", "check_fail", "stale"]
STUDY_PREFIX = "/build/"
# Columns that the tables below define themselves; a factor of a matrix must not use these names.
RESERVED_COLUMNS = {"config", "rep", "mode", "tid", "seq", "category", "creator", "parent", "obj", "api", "main",
                    "status", "runs", "stable", "exit", "signal", "timeout", "seconds", "allocs", "lost",
                    "remaining", *CRITERIA, *EVENT_KINDS}
RESERVED_PREFIXES = ("n_", "sum_", "text_", "vg_", "os_", "api_")


def load_events(path):
    events = []
    if not os.path.exists(path):
        return events
    with open(path, errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                events.append({"seq": -1, "ev": "corrupt_line", "tid": 0, "api": "", "obj": "",
                               "addr": "", "val": line[:80]})
    events.sort(key=lambda e: e["seq"])
    return events


# Frames of allocation functions: objects that only allocate on behalf of their caller, and allocation
# entry points of oneTBB (called from its headers, i.e. from the code that uses its containers).
ALLOCATOR_OBJECTS = re.compile(r"/(vgpreload_[^/]*|libc\.so[^/]*|libstdc\+\+\.so[^/]*|ld-linux[^/]*|libtbbmalloc[^/]*)$")
ALLOCATOR_FUNCTIONS = re.compile(r"(^|::)(cache_aligned_allocate|allocate_memory|allocate)\(")


def allocated_by_study(frames):
    """Whether a block was allocated by code of the study: the innermost frame that is not an allocation
    function belongs to a program or library of the study. A block that a threading runtime allocates
    for itself (even while called from the study code) is not attributed to the study.

    A frame without an object is code that is no longer mapped when Valgrind writes its report, i.e., code
    of a library that was unloaded with dlclose. The libraries that the programs of the study unload are
    libraries of the study, so a block allocated by such code is attributed to the study, whoever called
    that code (a program of the study, or a runtime that runs a region or a task of the library). A
    runtime that was unloaded together with the library that brought it in could not be told from the
    library in this way; in the stored runs, every such lost block was allocated by code that a program
    of the study called directly."""
    for obj, fn in frames:
        if ALLOCATOR_OBJECTS.search(obj) or ALLOCATOR_FUNCTIONS.search(fn or ""):
            continue
        if not obj:
            return True
        return obj.startswith(STUDY_PREFIX)
    return False


def parse_valgrind(path):
    """Returns (definitely+indirectly lost bytes allocated by study code, all lost bytes, reachable bytes,
    number of non-leak errors, kinds of non-leak errors)."""
    res = {"vg_lost_study": 0, "vg_lost_all": 0, "vg_reachable": 0, "vg_errors": 0, "vg_error_kinds": ""}
    if not os.path.exists(path):
        return None
    with open(path, errors="replace") as f:
        text = f.read()
    # Valgrind 3.26 does not close <still_reachable> in <leak_summary>; the summary is not used here.
    text = re.sub(r"<leak_summary>.*?</leak_summary>", "", text, flags=re.S)
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        res["vg_errors"] = -1
        return res
    kinds = Counter()
    for err in root.iter("error"):
        kind = err.findtext("kind", "")
        nbytes = 0
        xw = err.find("xwhat")
        if xw is not None:
            nbytes = int(xw.findtext("leakedbytes", "0"))
        in_study = allocated_by_study([(fr.findtext("obj", ""), fr.findtext("fn", "")) for fr in err.iter("frame")])
        if kind in ("Leak_DefinitelyLost", "Leak_IndirectlyLost"):
            res["vg_lost_all"] += nbytes
            if in_study:
                res["vg_lost_study"] += nbytes
        elif kind in ("Leak_StillReachable", "Leak_PossiblyLost"):
            res["vg_reachable"] += nbytes
        else:
            res["vg_errors"] += 1
            kinds[kind] += 1
    res["vg_error_kinds"] = ";".join(f"{k}:{v}" for k, v in sorted(kinds.items()))
    return res


def analyze_run(events, exitinfo, timeout):
    """Derives the per-run facts. Returns (run row, thread rows, api rows, object rows)."""
    pid = None
    for e in events:
        if e["ev"] == "process_start":
            pid = int(e["val"])
    alive = {int(e["val"]) for e in events if e["ev"] == "alive_at_exit"}
    reached_end = any(e["ev"] == "process_end" for e in events)
    starts = {e["tid"]: e["val"] for e in events if e["ev"] == "os_start"}
    returned = {e["tid"] for e in events if e["ev"] in ("os_return", "os_exit_call")}
    seq_return = {}
    for e in events:
        if e["ev"] in ("os_return", "os_exit_call") and e["tid"] not in seq_return:
            seq_return[e["tid"]] = e["seq"]
    seq_main_end = next((e["seq"] for e in events if e["ev"] == "main_end"), None)

    # Threads whose start routine returned after main() had returned (or, without a "main_end" event,
    # after the probe's snapshot of the threads at exit) were terminated by their runtime during process
    # exit (libomp does this after the probe's ELF destructor ran, so they are also in the snapshot).
    exit_cut = seq_main_end
    if exit_cut is None:
        exit_cut = min((e["seq"] for e in events if e["ev"] == "alive_at_exit"), default=None)

    def category(tid):
        if tid == pid:
            return "main"
        if tid in seq_return:
            return "exit" if exit_cut is not None and seq_return[tid] > exit_cut else "ended"
        if tid in alive:
            return "alive"
        if reached_end:
            return "ended"
        return "unknown"

    tids = sorted({e["tid"] for e in events})
    threads = []
    api_rows = []
    served = defaultdict(list)
    seen_tid = set()
    for e in events:
        if e["ev"] == "api_begin":
            reused = e["tid"] in seen_tid
            seen_tid.add(e["tid"])
            served[e["tid"]].append(e["api"])
            api_rows.append({"api": e["api"], "tid": e["tid"], "seq": e["seq"], "category": category(e["tid"]),
                             "os_reused": int(reused), "main": int(e["tid"] == pid)})
    for tid in tids:
        info = starts.get(tid, {}) if isinstance(starts.get(tid), dict) else {}
        threads.append({"tid": tid, "category": category(tid), "creator": info.get("creator", ""),
                        "parent": info.get("parent", ""), "n_api": len(served[tid]),
                        "api_first": served[tid][0] if served[tid] else "",
                        "api_last": served[tid][-1] if served[tid] else ""})

    counts = Counter(e["ev"] for e in events)
    # Objects: per (name, category) counts and the timing of destructors.
    objs = defaultdict(Counter)
    allocs = {}  # addr -> (obj, tid)
    freed = set()
    flushed = set()
    for e in events:
        ev = e["ev"]
        if ev not in EVENT_KINDS:
            continue
        key = (e["obj"], category(e["tid"]))
        objs[key][ev] += 1
        if ev in ("dtor", "fini", "free"):
            tid = e["tid"]
            if tid == pid:
                if seq_main_end is not None and e["seq"] > seq_main_end:
                    objs[key][ev + "_at_process_exit"] += 1
            elif tid in seq_return and e["seq"] > seq_return[tid]:
                objs[key][ev + "_at_thread_exit"] += 1
        if ev == "alloc":
            allocs[(e["obj"], e["addr"])] = (e["obj"], e["tid"])
            freed.discard((e["obj"], e["addr"]))
            flushed.discard((e["obj"], e["addr"]))
        elif ev == "free":
            freed.add((e["obj"], e["addr"]))
        elif ev == "flush":
            flushed.add((e["obj"], e["addr"]))
    # Constructions in threads that never used the object (eager construction), and addresses of an
    # object used by more than one OS thread at overlapping times (state shared instead of per-thread;
    # the same address used one after another is normal, since thread stacks and TLS blocks are reused).
    used_by = defaultdict(set)
    spans = defaultdict(dict)  # (obj, addr) -> tid -> [first seq, last seq]
    for e in events:
        if e["ev"] in ("use", "use_uninit"):
            used_by[e["obj"]].add(e["tid"])
            span = spans[(e["obj"], e["addr"])].setdefault(e["tid"], [e["seq"], e["seq"]])
            span[1] = e["seq"]
    for e in events:
        if e["ev"] == "ctor" and e["tid"] not in used_by[e["obj"]]:
            objs[(e["obj"], category(e["tid"]))]["ctor_without_use"] += 1
    shared_addrs = 0
    for per_tid in spans.values():
        end = -1
        for first, last in sorted(per_tid.values()):
            if first <= end:
                shared_addrs += 1
                break
            end = max(end, last)
    lost = [a for a, (o, t) in allocs.items() if a not in freed and category(t) in ("ended", "exit")]
    remaining = [a for a in allocs if a not in freed]
    ext = [a for a in allocs if a[0].endswith("+ext")]
    unflushed = [a for a in ext if a not in flushed]
    global_inits = Counter(e["obj"] for e in events if e["ev"] == "global_init")
    live = Counter()
    repeated_global = 0
    for e in events:
        if e["ev"] == "global_init":
            if live[e["obj"]] > 0:
                repeated_global += 1
            live[e["obj"]] += 1
        elif e["ev"] == "global_fini" and live[e["obj"]] > 0:
            live[e["obj"]] -= 1

    sig = exitinfo.get("signal", 0)
    secs = float(exitinfo.get("seconds", 0))
    timed_out = bool(exitinfo.get("timeout")) or (sig == 9 and secs >= timeout)
    crit = {
        "C1": counts["use_uninit"] == 0,
        "C2": repeated_global == 0,
        "C3": exitinfo.get("exit", -1) == 0 and not timed_out and reached_end,
        "C4": counts["check_fail"] == 0,
        "C5": (len(lost) == 0) if allocs else None,
        "C6": (len(remaining) == 0) if allocs else None,
        "C7": (len(unflushed) == 0) if ext else None,
        "C8": counts["stale"] == 0,
    }
    run = {
        "exit": exitinfo.get("exit", ""), "signal": sig, "timeout": int(timed_out), "seconds": secs,
        "reached_end": int(reached_end),
        "os_threads": len(tids), "os_created": len(starts),
        "alive_at_exit": len({t for t in alive - {pid} if t not in seq_return}),
        "ended_at_exit": len({t for t in seq_return if category(t) == "exit"}),
        "api_threads": len(api_rows), "api_os_threads": len({r["tid"] for r in api_rows}),
        "allocs": len(allocs), "lost": len(lost), "remaining": len(remaining),
        "ext_objects": len(ext), "unflushed": len(unflushed),
        "global_inits": sum(global_inits.values()),
        "repeated_global_inits": repeated_global,
        "shared_addrs": shared_addrs,
    }
    for k in EVENT_KINDS:
        run["n_" + k] = counts[k]
    # Experiment-specific events ("x_..."): count and sum of values, per event and object name.
    for e in events:
        if e["ev"].startswith("x_") and isinstance(e["val"], (int, float)):
            col = e["ev"] + (f"[{e['obj']}]" if e["obj"] else "")
            run["n_" + col] = run.get("n_" + col, 0) + 1
            run["sum_" + col] = run.get("sum_" + col, 0) + e["val"]
    # Text-valued experiment-specific events: the distinct values, per event and object name.
    texts = {}
    for e in events:
        if e["ev"].startswith("x_") and isinstance(e["val"], str):
            texts.setdefault("text_" + e["ev"] + (f"[{e['obj']}]" if e["obj"] else ""), set()).add(e["val"])
    for col, vals in sorted(texts.items()):
        run[col] = " | ".join(sorted(vals))
    for c in CRITERIA:
        run[c] = "NA" if crit[c] is None else ("pass" if crit[c] else "fail")
    obj_rows = []
    for (name, cat), cnt in sorted(objs.items()):
        row = {"obj": name, "category": cat}
        for k in EVENT_KINDS + ["ctor_without_use"] + [x + s for x in ("dtor", "fini", "free")
                                                       for s in ("_at_thread_exit", "_at_process_exit")]:
            row[k] = cnt[k]
        obj_rows.append(row)
    return run, threads, api_rows, obj_rows


def stdout_table(path):
    """Rows of a CSV table that a run printed on its standard output (a header of identifiers, then rows
    with the same number of fields; lines starting with '#' are skipped), or [] if there is none."""
    if not os.path.exists(path):
        return []
    with open(path, errors="replace") as f:
        lines = [ln.rstrip("\n") for ln in f if ln.strip() and not ln.startswith("#")]
    if len(lines) < 2:
        return []
    header = lines[0].split(",")
    if len(header) < 2 or not all(re.fullmatch(r"[a-z_][a-z0-9_]*", h) for h in header):
        return []
    rows = [ln.split(",") for ln in lines[1:]]
    if any(len(r) != len(header) for r in rows):
        return []
    return [dict(zip(header, r)) for r in rows]


def write_csv(path, rows, first=()):
    keys = list(first)
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def aggregate(values):
    vals = [v for v in values if v != "NA"]
    if not vals:
        return "NA"
    if all(v == "pass" for v in vals):
        return "pass"
    if all(v == "fail" for v in vals):
        return "fail"
    return "mixed"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    rdir = sys.argv[1]
    with open(os.path.join(rdir, "configs.json")) as f:
        cfg = json.load(f)
    factor_names = []
    for c in cfg["configs"]:
        for k in c["factors"]:
            if k not in factor_names:
                factor_names.append(k)
    clash = [k for k in factor_names if k in RESERVED_COLUMNS or k.startswith(RESERVED_PREFIXES)]
    if clash:
        sys.exit(f"factor names that are also columns of the processed tables: {', '.join(clash)}; "
                 "rename them in the matrix")

    runs, threads, apis, objects, verdicts = [], [], [], [], []
    measurements = []
    for c in cfg["configs"]:
        cdir = os.path.join(rdir, "raw", c["id"])
        if not os.path.isdir(cdir):
            continue  # not run (filtered)
        base = {"config": c["id"], **{k: c["factors"].get(k, "") for k in factor_names}}
        status = open(os.path.join(cdir, "status")).read().strip() if os.path.exists(
            os.path.join(cdir, "status")) else "missing"
        if status == "build_failed":
            verdicts.append({**base, "status": "build_failed", **{k: "NA" for k in CRITERIA}})
            continue
        per_rep = []
        vg = None
        for rep_dir in sorted(glob.glob(os.path.join(cdir, "rep-*"))):
            rep = os.path.basename(rep_dir)[4:]
            exitinfo = {}
            if os.path.exists(os.path.join(rep_dir, "exit.json")):
                with open(os.path.join(rep_dir, "exit.json")) as f:
                    exitinfo = json.load(f)
            events = load_events(os.path.join(rep_dir, "events.jsonl"))
            run, thr, api, obj = analyze_run(events, exitinfo, c["timeout"])
            mode = exitinfo.get("mode", "native")
            for row in stdout_table(os.path.join(rep_dir, "stdout")):
                clash = [k for k in row if k in base or k in ("rep", "mode")]
                if clash:
                    sys.exit(f"{c['id']}: columns of the printed table that are also factors: {', '.join(clash)}")
                measurements.append({**base, "rep": rep, "mode": mode, **row})
            if mode == "valgrind":
                vg = parse_valgrind(os.path.join(rep_dir, "valgrind.xml"))
                run.update(vg or {})
                # Only the memory errors of the valgrind run count for C3; its exit status and time
                # are not comparable with native runs.
                run["C3_memory"] = "NA" if vg is None else ("fail" if vg["vg_errors"] != 0 else "pass")
                if vg is not None and vg["vg_lost_study"] > 0 and run["C5"] != "fail":
                    run["C5"] = "fail"
                elif vg is not None and run["C5"] == "NA":
                    run["C5"] = "pass" if vg["vg_lost_study"] == 0 else "fail"
            key = {**base, "rep": rep, "mode": mode}
            runs.append({**key, **run})
            threads += [{**key, **t} for t in thr]
            apis += [{**key, **a} for a in api]
            objects += [{**key, **o} for o in obj]
            per_rep.append(run)
        native = [r for r in per_rep if "vg_lost_all" not in r]
        verdict = {**base, "status": status, "runs": len(native)}
        for crit in CRITERIA:
            verdict[crit] = aggregate([r[crit] for r in native])
            # The valgrind run can only add a failure (memory error for C3, leak for C5); its own exit
            # status and timing are not comparable with the native runs.
            extra = {"C3": "C3_memory", "C5": "C5"}.get(crit)
            vg_vals = [r[extra] for r in per_rep if "vg_lost_all" in r and extra in r]
            if vg_vals:
                vg_val = aggregate(vg_vals)
                if verdict[crit] == "NA":
                    verdict[crit] = vg_val
                elif vg_val == "fail" and verdict[crit] == "pass":
                    verdict[crit] = "fail"
        verdict["stable"] = int(all(
            len({r[k] for r in native}) <= 1
            for k in ["exit", "os_created", "alive_at_exit", "ended_at_exit", "api_os_threads", "lost", "remaining"]
            + ["n_" + e for e in EVENT_KINDS]))
        if vg is not None:
            verdict.update(vg)
        verdicts.append(verdict)

    pdir = os.path.join(rdir, "processed")
    os.makedirs(pdir, exist_ok=True)
    write_csv(os.path.join(pdir, "runs.csv"), runs)
    write_csv(os.path.join(pdir, "threads.csv"), threads)
    write_csv(os.path.join(pdir, "api.csv"), apis)
    write_csv(os.path.join(pdir, "objects.csv"), objects)
    write_csv(os.path.join(pdir, "verdicts.csv"), verdicts)
    if measurements:
        write_csv(os.path.join(pdir, "measurements.csv"), measurements)
    bad = Counter()
    for v in verdicts:
        for crit in CRITERIA:
            if v[crit] in ("fail", "mixed"):
                bad[crit] += 1
    print(f"checked {len(verdicts)} configurations, {len(runs)} runs; "
          f"configurations failing a criterion: {dict(sorted(bad.items())) or 'none'}")


if __name__ == "__main__":
    main()
