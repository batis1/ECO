"""Paired, blocked CLP experiments. Requires Linux with cgroup v2 and Landlock."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys

from build import ROOT, TARGETS, digest

sys.path.insert(0, str(ROOT / "resource"))
from campaign import run
from policies import marks

LAYOUTS = ["original4", "control4"] + [f"native{n}" for n in TARGETS]
PAIRS = [["i4", "i5"], ["i0", "i1"], ["i2", "i3"]]


def schedule(phase):
    if phase in ("overlap", "policy"):
        from overlap import schedule as overlap_schedule
        return overlap_schedule(phase == "policy")
    if phase == "order":
        tasks = [(name, mode, 96, i) for i in (0, 1, 2)
                 for name in ("mixed16", "group64", "native16", "native64")
                 for mode in ("fused", "guarded", "exists")]
    elif phase == "screen":
        tasks = [(name, mode, 96, 0) for name in LAYOUTS for mode in ("guarded", "fused")]
        tasks += [(name, "fused", 512, 0) for name in ("original4", "control4", "native64")]
    else:
        tasks = [(name, mode, 96, i) for i in (1, 2, 3) for name in LAYOUTS
                 for mode in ("guarded", "fused")]
    random.Random(20261226).shuffle(tasks)
    return tasks


def validate(row, wanted):
    if row["mark"] in wanted and row.get("container_name") != row["mark"].rsplit("_", 1)[0]:
        raise ValueError("mark does not imply service, guard would drop records")


def validate_catalog(loc, layout):
    catalog = loc.parent / "catalog.json"
    if "catalog_hash" not in layout or digest(catalog) != layout["catalog_hash"]:
        raise ValueError("missing or changed catalog")
    entries = json.loads(catalog.read_text())
    ids = [entry["id"] for entry in entries]
    if (not ids or len(ids) != len(set(ids)) or set(ids) != {p.name for p in loc.iterdir()}
            or not all(isinstance(e.get(k), dict) for e in entries for k in ("owners", "labels"))):
        raise ValueError("incomplete index inventory")


def verify(base, blind, clp, *, indexed=False):
    meta = json.loads((base / "manifest.json").read_text())
    if digest(clp) != meta["clp_sha256"]:
        raise ValueError("binary changed")
    wanted = set(marks(6, "error"))
    paths = sorted(blind.glob("*.jsonl"))
    saved = (ROOT / "results/resource/layouts.jsonl").read_text().splitlines()
    spec, = [x for x in map(json.loads, saved) if x["layout"] == "near-mixed"]
    if [digest(p) for p in paths] != spec["blind_hashes"]:
        raise ValueError("blind input changed")
    for path in paths:
        counts = Counter()
        with path.open("rb") as src:
            for row in map(json.loads, src):
                validate(row, wanted)
                counts[row["mark"]] += 1
        if dict(counts) != meta["oracle"][path.stem]:
            raise ValueError("source counts changed")
    for layout in meta["layouts"]:
        loc = base / layout["layout"] / "archives"
        if indexed:
            validate_catalog(loc, layout)
        if {p.name: digest(p) for p in loc.iterdir()} != {x["id"]: x["sha256"] for x in layout["files"]}:
            raise ValueError("archive inventory changed")
    return meta["oracle"]


def classify(row, oracle):
    if row["memory_events"]["oom_kill"]:
        return "oom"
    if row["error"].endswith(" deadline"):
        return "timeout"
    if row["exit"] or not row["result"]:
        return "error"
    feats = marks(row["width"], row["kind"])
    expected = [(cid, [oracle[cid].get(f, 0) for f in feats]) for cid in row["cases"]]
    actual = [(job["cid"], job["vector"]) for job in row["result"]["jobs"]]
    if actual != expected:
        return "wrong"
    return "late" if row["elapsed_ms"] > 12000 else "exact"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("screen", "repeat", "order", "overlap", "policy"))
    parser.add_argument("--additional", type=Path)
    parser.add_argument("--retry-resident", type=Path, help="repeat only prior batches with resident pages")
    for key in ("clp", "reducer", "blind", "base", "output"):
        parser.add_argument(key, type=Path)
    a = parser.parse_args()
    tasks = schedule(a.phase)
    if a.retry_resident:
        rows = list(map(json.loads, a.retry_resident.read_text().splitlines()))
        if [(r["layout"], r["mode"], r["max_bytes"] >> 20, r["repeat"]) for r in rows] != tasks:
            raise ValueError("retry requires the complete original schedule")
        tasks = [t for t, r in zip(tasks, rows) if r["pre_resident"]]
    if os.geteuid() != 0 or os.sysconf("SC_PAGE_SIZE") != 4096:
        raise SystemExit("use a dedicated Linux test guest with cgroup privileges and 4K pages")
    os.environ["TRIAGE_REDUCER"] = str(a.reducer.resolve())
    indexed = a.phase in ("policy", "overlap")
    oracle = verify(a.base, a.blind, a.clp, indexed=indexed)
    if a.phase in ("order", "policy"):
        if not a.additional or verify(a.additional, a.blind, a.clp, indexed=indexed) != oracle:
            raise ValueError("order experiment requires additional matching archives")
    grp = Path("/sys/fs/cgroup") / f"archive-layout-{os.getpid()}"
    grp.mkdir()
    try:
        controllers = (grp / "cgroup.controllers").read_text().split()
        (grp / "cgroup.subtree_control").write_text("+memory +cpu" + (" +io" if "io" in controllers else ""))
        with a.output.open("x") as out:
            for name, mode, cap, block in tasks:
                spec = dict(mode=mode, contract="count", cases=PAIRS[block % 3], concurrency=1,
                            width=6, kind="error", split="exploratory", repeat=block)
                base = a.base if name in LAYOUTS or a.phase == "overlap" or name in ("all", "spread") else a.additional
                r = run(grp, a.clp, base / name, spec, 1, False, limit_mib=cap)
                r["status"] = classify(r, oracle)
                r["io_controller"] = "io" in controllers
                out.write(json.dumps(r) + "\n")
                out.flush()
                print(name, mode, cap, block, r["status"], round(r["elapsed_ms"]), r["pre_resident"], flush=True)
                if r["status"] in ("wrong", "error"):
                    raise RuntimeError(r["error"] or "incorrect retrieval")
    finally:
        grp.rmdir()


if __name__ == "__main__":
    main()
