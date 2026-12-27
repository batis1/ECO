"""Construct the test workload independently of the timed query engine."""
import csv
import io
import json
from pathlib import Path
import sys
import zipfile

from fetch import SOURCES
from prepare import digest


def extend(root, name):
    snapshot = root / name
    meta = json.loads((snapshot / "manifest.json").read_text())
    src = root / f"{name}.zip"
    if digest(src) != meta["source"]:
        raise ValueError("source changed")
    qs = meta["queries"].copy()
    new = []
    for q in qs:
        if q["frequency"] == "common" and q["id"].endswith("-narrow"):
            j = q["id"].split("-")[0]
            new.append(dict(q, id=j+"-filtered", lo=1, hi=meta["n"]))
            new.append(dict(q, id=j+"-interior", lo=meta["n"]//8, hi=meta["n"]*7//8))
    truth = json.loads((root / (name+".oracle")).read_text())
    for q in new:
        truth[q["id"]] = 0
    with zipfile.ZipFile(src) as z, z.open(f"{name}/{name}_full.log_structured.csv") as stream:
        for i, r in enumerate(csv.DictReader(io.TextIOWrapper(stream, encoding="utf8", newline="")), 1):
            for q in new:
                if q["lo"] <= i <= q["hi"] and r["EventId"] == q["event"] and len(r["Content"].encode()) >= q["min_size"]:
                    truth[q["id"]] += 1
    with (root / (name+".queries")).open("x") as f:
        json.dump(qs+new, f)
    with (root / (name+".answers")).open("x") as f:
        json.dump(truth, f)


if __name__=="__main__":
    for name in SOURCES:
        extend(Path(sys.argv[1]), name)
