"""Vary field overlap while preserving every source line and every target count."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time

from build import digest, MIB, ROOT

LEVELS = {"clean": 0, "one": 1, "half": 6, "all": 12, "spread": 12}
EXTRA = {"errors1": 1, "errors3": 3, "errors6": 6}
MODES = ("fused", "exists", "service_index", "mark_index")


def schedule(policy=False):
    names = ("all", *EXTRA, "spread") if policy else LEVELS
    modes = ("fused", "mark_index", "one_or_scan") if policy else MODES
    tasks = [(name, mode, 96, i) for name in names for mode in modes for i in range(3)]
    random.Random(12362).shuffle(tasks)
    return tasks


def distribute(row, level, moved):
    # Distinct cases each contribute twelve frontend records. Never generate events.
    n = (LEVELS | EXTRA)[level]
    if not n:
        return None
    errors = level == "spread" or level in EXTRA
    eligible = row["mark"].endswith("_error") if errors else row["mark"] == "frontend_ok"
    if eligible and moved < 12:
        return moved % n
    return None


def partition(paths, sources, blind, level):
    counts, moved = {}, {}
    with ExitStack() as stack:
        output = [stack.enter_context(p.open("xb")) for p in paths]
        for i in range(4):
            with (sources / f"background-{i}.jsonl").open("rb") as src:
                for j in range(3):
                    dst = output[3*i+j]
                    while dst.tell() < 12*MIB:
                        line = src.readline()
                        if not line or not line.startswith(b'{"cid":"ambient","mark":"ambient_ok","message":"'):
                            raise ValueError("expected ambient data")
                        dst.write(line)
        for i, case in enumerate(blind):
            counts[case.stem] = Counter()
            moved[case.stem] = 0
            with case.open("rb") as f:
                for line in f:
                    row = json.loads(line)
                    if row["cid"] != case.stem:
                        raise ValueError("case key changed")
                    counts[case.stem][row["mark"]] += 1
                    k = distribute(row, level, moved[case.stem])
                    if k is not None:
                        moved[case.stem] += 1
                    output[12 + i if k is None else k].write(line)
    return counts, moved


def make(clp, base, sources, blind, level):
    out = base / level
    arc = out / "archives"
    arc.mkdir(parents=True)
    catalog, files = [], []
    index_s, ingest_s = 0, 0
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        paths = [Path(tmp) / str(i) for i in range(18)]
        oracle, moved = partition(paths, sources, blind, level)
        source_bytes = sum(p.stat().st_size for p in paths)
        for p in paths:
            before = set(arc.iterdir())
            start = time.monotonic()
            subprocess.run([clp, "c", "--single-file-archive", arc, p], check=True, stdout=subprocess.DEVNULL)
            ingest_s += time.monotonic() - start
            new, = set(arc.iterdir()) - before
            files.append(dict(id=new.name, sha256=digest(new), size=new.stat().st_size))
            start = time.monotonic()
            owners, labels = defaultdict(set), defaultdict(set)
            with p.open("rb") as src:
                for row in map(json.loads, src):
                    labels[row["cid"]].add(row["mark"])
                    if row.get("container_name"):
                        owners[row["cid"]].add(row["container_name"])
            catalog.append(dict(id=new.name, owners={k:sorted(v) for k,v in owners.items()},
                                labels={k:sorted(v) for k,v in labels.items()}))
            index_s += time.monotonic() - start
            with new.open("rb") as f:
                os.fsync(f.fileno())
    start = time.monotonic()
    meta = out / "catalog.json"
    meta.write_text(json.dumps(catalog, sort_keys=True, separators=(",",":")))
    index_s += time.monotonic()-start
    return dict(layout=level, files=files, source_bytes=source_bytes, moved=moved,
                catalog_hash=digest(meta), catalog_bytes=meta.stat().st_size, index_s=index_s,
                ingest_s=ingest_s, with_field=sum(bool(a["owners"]) for a in catalog[:12])), oracle


def main(clp, sources, blind, base, *, extra=False):
    base.mkdir()
    paths = sorted(blind.glob("*.jsonl"))
    frozen = json.loads((Path(__file__).parent / "primary.json").read_text())
    ref, = [r for r in map(json.loads, (ROOT / "results/resource/layouts.jsonl").read_text().splitlines())
            if r["layout"] == "near-mixed"]
    if [digest(p) for p in paths] != ref["blind_hashes"]:
        raise ValueError("unexpected incident data")
    rows = []
    for level, n in (EXTRA if extra else LEVELS).items():
        row, oracle = make(clp, base, sources, paths, level)
        if oracle != frozen["oracle"] or row["with_field"] != n:
            raise ValueError("workload mismatch")
        rows.append(row)
        print(level, row["source_bytes"], row["moved"], flush=True)
    if len({r["source_bytes"] for r in rows}) != 1:
        raise ValueError("workload byte count changed")
    (base / "manifest.json").write_text(json.dumps(dict(layouts=rows, oracle=oracle,
                                                        clp_sha256=digest(clp)), indent=2))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:5]), extra=sys.argv[5:] == ["--extra"])
