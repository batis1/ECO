"""Validate completeness and produce paired summaries. No CLP or raw archives needed."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import statistics
import sys

from benchmark import METHODS, REPEATS, TEST, train
from optimizer import sha

HERE = Path(__file__).resolve().parent


def load(folder, name):
    meta = json.loads((folder/(name+".json")).read_text())
    rows = [json.loads(line) for line in (folder/(name+".jsonl")).read_text().splitlines()]
    qs = {q["id"]:q for q in meta["queries"]}
    methods = ["native","aggregate","scope"] if name=="Hadoop" else METHODS
    expected = {(qid, rep, method) for qid in qs for rep in range(REPEATS) for method in methods}
    expected.update((next(iter(qs)), -1, m) for m in methods)
    cells = defaultdict(list)
    for r in rows:
        key = r["qid"], r["rep"], r["method"]
        if key not in expected or not r["exact"] or not r["us"]>0 or r["dataset"] != name:
            raise ValueError(("duplicate or bad row", key))
        expected.remove(key)
        if r["value"] != meta["answers"][r["qid"]]:
            raise ValueError(("wrong",key))
        if r["rep"]>=0:
            cells[r["qid"],r["method"]].append(r)
    if expected:
        raise ValueError(("missing rows", len(expected)))
    return meta, cells


def summarize(folder, name):
    meta, cells = load(folder, name)
    med = {k:statistics.median(r["us"] for r in rs)/1000 for k,rs in cells.items()}
    qs = list(meta["answers"])
    ms = {m:sum(med[q,m] for q in qs) for m in METHODS}
    best = min(METHODS[:-1],key=ms.get)
    base = min(["native","single"], key=ms.get)
    wins = sum(med[q,"adaptive"] < med[q,base] for q in qs)
    routes = Counter(cells[q,"adaptive"][0]["plan"] for q in qs)
    delta = (ms["native"]-ms["adaptive"])/len(qs)
    return dict(dataset=name, rows=meta["n"], queries=len(qs), **ms, best_native=base,
                best_fixed=best, native_ratio=ms[base]/ms["adaptive"], fixed_ratio=ms[best]/ms["adaptive"],
                wins=wins, no_clp=routes["metadata"], scope=routes["scoped"],
                batch=routes["batch"], full=routes["native"], index_ms=meta["index_s"]*1000,
                overhead=100*meta["index_bytes"]/meta["shard_bytes"],
                amortize_queries=meta["index_s"]*1000/delta if delta>0 else None)


def audit(primary):
    lock = json.loads((primary/"policy.json").read_text())
    if not all(sha(HERE/k) == h for k,h in lock["code"].items()):
        raise ValueError("calibration files changed")
    _, training = load(primary,"Hadoop")
    if train([r for rows in training.values() for r in rows]) != lock["rule"]:
        raise ValueError("training results changed")
    import hashlib
    for name in ["Hadoop", *TEST]:
        meta, _ = load(primary,name)
        if hashlib.sha256(json.dumps(meta["queries"]).encode()).hexdigest() != lock["queries"][name]:
            raise ValueError("workload changed")


if __name__ == "__main__":
    primary = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/"heldout"
    audit(primary)
    extras = [Path(sys.argv[2])] if len(sys.argv)>2 else [HERE/"stress"]
    for folder in [primary,*extras]:
        if not folder.exists():
            continue
        rows = [summarize(folder,n) for n in TEST]
        print(folder.name, list(rows[0]))
        for row in rows:
            print(*(round(v,2) if isinstance(v,float) else v for v in row.values()))
        with (folder/"summary.csv").open("w", newline="") as f:
            w = csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
