"""Separate calibration and held-out paired evaluation. Run from project root on Linux."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import platform
import random
import statistics
import time

from fetch import SOURCES
from optimizer import Query, Snapshot, sha

HERE = Path(__file__).resolve().parent
REPEATS = 5
SEED = 19077
TEST = tuple(k for k in SOURCES if k != "Hadoop")
METHODS = ["native", "single", "prune", "aggregate", "adaptive"]


def train(rows):
    times = defaultdict(list)
    residual = {}
    for r in rows:
        times[r["qid"], r["method"]].append(r["us"])
        if r["method"] == "aggregate":
            residual[r["qid"]] = r["residual"]
    med = {k:statistics.median(v) for k,v in times.items()}
    candidates = []
    for cutoff in (0.5, 0.75, 0.9375, 1.0, 1.0625):
        for scoped in (False, True):
            def strategy(n):
                if n == 1 and scoped:
                    return "scope"
                return "native" if n/16 >= cutoff else "aggregate"
            cost = sum(med[k, strategy(n)] for k,n in residual.items())
            candidates.append(dict(full_at=cutoff, scope_one=scoped, train_us=cost))
    return min(candidates, key=lambda r:r["train_us"])


def trial(folder, clp, name, dest, methods, rule):
    rng = random.Random(SEED + sum(map(ord, name)))
    qs = json.loads((folder / (name+".queries")).read_text())
    answers = json.loads((folder / (name+".answers")).read_text())
    start = time.perf_counter()
    db = Snapshot(folder/name, clp)
    opened = time.perf_counter()-start
    info = json.loads((folder/name/"manifest.json").read_text())
    info.update(queries=qs, answers=answers, validate_s=opened, cpu=sorted(os.sched_getaffinity(0)),
                system=platform.release(), py=platform.python_version())
    with (dest / (name+".json")).open("x") as f:
        json.dump(info, f, indent=2)
    output = []
    with (dest / (name+".jsonl")).open("x") as log:
        for rep in range(-1,REPEATS):
            jobs = qs[:] if rep >= 0 else qs[:1]
            rng.shuffle(jobs)
            for q in jobs:
                query = Query.parse(q)
                order = methods[:]
                rng.shuffle(order)
                db.check()
                for pos, method in enumerate(order):
                    row = db.execute(query, method, rule)
                    row.update(qid=q["id"], rep=rep, method=method, ordinal=pos, dataset=name)
                    row["exact"] = row["value"] == answers[q["id"]]
                    print(json.dumps(row), file=log, flush=True)
                    if not row["exact"]:
                        raise RuntimeError((name, row, answers[q["id"]]))
                    if rep >= 0:
                        output.append(row)
                db.check()
            print(name, rep, len(output), flush=True)
    return output


def main():
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["train","test"])
    for arg in ("root","clp","dest"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    a.dest.mkdir(exist_ok=True)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    code = {n:sha(HERE/n) for n in ("optimizer.py","benchmark.py","prepare.py","workload.py","fetch.py")}
    sealed = a.dest/"policy.json"
    if a.stage == "train":
        rows = trial(a.root,a.clp,"Hadoop",a.dest,["native","aggregate","scope"],None)
        rule = train(rows)
        lock = dict(rule=rule, code=code, training="Hadoop", test=TEST,
                    queries={k:sha(a.root/(k+".queries")) for k in SOURCES})
        with sealed.open("x") as f:
            json.dump(lock, f, indent=2)
        print(rule)
    else:
        lock = json.loads(sealed.read_text())
        if lock["code"] != code or lock["test"] != list(TEST):
            raise ValueError("changed code or split, start a new experiment")
        for name in TEST:
            if lock["queries"][name] != sha(a.root/(name+".queries")):
                raise ValueError("changed workload")
            trial(a.root, a.clp, name, a.dest, METHODS, lock["rule"])


if __name__ == "__main__":
    main()
