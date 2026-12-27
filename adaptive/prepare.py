"""Project each dataset into the same typed log schema, without reordering its rows."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile

from fetch import fetch, SOURCES

SHARDS = 16
SEED = 64529


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def rows(src, name):
    csv.field_size_limit(16 << 20)
    with zipfile.ZipFile(src) as z, z.open(f"{name}/{name}_full.log_structured.csv") as stream:
        for i, row in enumerate(csv.DictReader(io.TextIOWrapper(stream, encoding="utf8", newline="")), 1):
            if not re.fullmatch(r"E\d+", row["EventId"]) or row["Content"] is None or None in row:
                raise ValueError((name, i, "schema"))
            yield dict(seq=i, event=row["EventId"], size=len(row["Content"].encode("utf8")),
                       message=row["Content"])


def workload(records):
    positions = {}
    for r in records:
        positions.setdefault(r["event"], []).append(r["seq"])
    keys = sorted(positions, key=lambda k: (-len(positions[k]), k))
    rng = random.Random(SEED)
    chosen = keys[:2] + keys[len(keys)//2:len(keys)//2+2] + keys[-2:]
    if len(set(chosen)) != 6:
        raise ValueError("insufficient distinct events")
    n = len(records)
    for j, key in enumerate(chosen):
        pos = positions[key]
        threshold = int(statistics.median_low(records[i-1]["size"] for i in pos))
        for kind, width in [("wide", 0.8), ("narrow", 0.17)]:
            length = int(width*n)
            anchor = rng.choice(pos)
            start = max(1, min(n-length+1, anchor-rng.randrange(length)))
            yield dict(id=f"{j}-{kind}", event=key, lo=start, hi=start+length-1,
                       min_size=0 if kind=="wide" else threshold,
                       frequency=["common","middle","rare"][j//2])


def summarize(part):
    stats = {}
    for r in part:
        size = r["size"]
        s = stats.setdefault(r["event"], [0, r["seq"], r["seq"], size, size])
        s[0] += 1
        s[2] = r["seq"]
        s[3] = min(s[3], size)
        s[4] = max(s[4], size)
    return stats


def compress(clp, folder, path):
    before = set(folder.iterdir())
    start = time.perf_counter()
    subprocess.run([clp,"c","--single-file-archive","--timestamp-key","seq",folder,path],
                   check=True, stdout=subprocess.DEVNULL)
    elapsed = time.perf_counter() - start
    archive, = set(folder.iterdir()) - before
    return archive, elapsed


def build(clp, root, name):
    src = fetch(root, name)
    data = list(rows(src, name))
    tasks = list(workload(data))
    out = root / name
    arc, mono = out/"shards", out/"single"
    arc.mkdir(parents=True)
    mono.mkdir()
    entries = []
    info = dict(dataset=name, n=len(data), source=digest(src), binary=digest(clp),
                index_s=0, compress_s=0, json_bytes=0)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        full = Path(tmp)/"all.jsonl"
        with full.open("wb") as whole:
            for i in range(SHARDS):
                part = data[len(data)*i//SHARDS:len(data)*(i+1)//SHARDS]
                path = Path(tmp)/f"part{i}.jsonl"
                with path.open("wb") as f:
                    for r in part:
                        line = json.dumps(r, ensure_ascii=False, separators=(",",":")).encode()+b"\n"
                        f.write(line)
                        whole.write(line)
                p, seconds = compress(clp, arc, path)
                info["compress_s"] += seconds
                t = time.perf_counter()
                stats = summarize(part)
                info["index_s"] += time.perf_counter() - t
                entries.append(dict(id=p.name, size=p.stat().st_size, stats=stats))
        info["json_bytes"] = full.stat().st_size
        p, info["single_s"] = compress(clp, mono, full)
    info["single_bytes"] = p.stat().st_size
    info["shard_bytes"] = sum(x["size"] for x in entries)
    t = time.perf_counter()
    idx = out/"index.json"
    idx.write_text(json.dumps(entries, separators=(",",":")))
    info["index_s"] += time.perf_counter() - t
    info["index_bytes"] = idx.stat().st_size
    info["seal"] = {str(p.relative_to(out)):digest(p) for p in [idx,*arc.iterdir(),*mono.iterdir()]}
    info["queries"] = tasks
    (out/"manifest.json").write_text(json.dumps(info, indent=2))
    # The evaluator alone sees these counts. Use the original CSV, not CLP or the index.
    truth = dict.fromkeys((q["id"] for q in tasks), 0)
    with zipfile.ZipFile(src) as z, z.open(f"{name}/{name}_full.log_structured.csv") as stream:
        for i, r in enumerate(csv.DictReader(io.TextIOWrapper(stream, encoding="utf8", newline="")), 1):
            for q in tasks:
                if q["lo"] <= i <= q["hi"] and r["EventId"] == q["event"] and len(r["Content"].encode()) >= q["min_size"]:
                    truth[q["id"]] += 1
    (root/(name+".oracle")).write_text(json.dumps(truth))
    print(name, info["n"], info["shard_bytes"], info["index_bytes"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("clp", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("names", nargs="+", choices=list(SOURCES))
    a = parser.parse_args()
    for name in a.names:
        build(a.clp, a.root, name)
