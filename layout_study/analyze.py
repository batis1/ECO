"""Audit the saved schedules, raw evidence and cache states before summarizing."""
import json
from pathlib import Path
from statistics import median
import sys

from run import PAIRS, classify, schedule

HERE = Path(__file__).resolve().parent


def read(path):
    return list(map(json.loads, path.read_text().splitlines()))


def checked(phase, root=HERE):
    rows = read(root / (phase + ".jsonl"))
    oracle = json.loads((root / "primary.json").read_text())["oracle"]
    replacements = iter(read(root / "retry.jsonl") if phase == "order" else [])
    result = []
    for task, first in zip(schedule(phase), rows, strict=True):
        r = next(replacements) if first["pre_resident"] else first
        for trial in (first, r):
            k = trial["layout"], trial["mode"], trial["max_bytes"], trial["repeat"]
            if k != (task[0], task[1], task[2] << 20, task[3]):
                raise ValueError("schedule mismatch")
            if (trial["cases"] != PAIRS[task[3] % 3] or trial["width"] != 6
                    or trial["kind"] != "error" or trial["contract"] != "count"
                    or trial["cores"] != 1 or trial["concurrency"] != 1):
                raise ValueError("workload mismatch")
            if classify(trial, oracle) != trial["status"] or trial["status"] not in ("oom", "exact", "timeout", "late"):
                raise ValueError("invalid result")
        if r["pre_resident"]:
            raise ValueError("cache not cold")
        result.append(r)
    if next(replacements, None):
        raise ValueError("extra replacement")
    return result


def summary(rows):
    for k in sorted({(r["layout"], r["mode"], r["max_bytes"] >> 20) for r in rows}):
        group = [r for r in rows if (r["layout"], r["mode"], r["max_bytes"] >> 20) == k]
        ok = [r for r in group if r["status"] == "exact"]
        def mid(f):
            return round(median(map(f, ok)), 2) if ok else None
        yield dict(layout=k[0], mode=k[1], cap=k[2], trials=len(group), exact=len(ok),
                   oom=sum(r["status"] == "oom" for r in group),
                   ms=mid(lambda r: r["elapsed_ms"]),
                   read_mib=mid(lambda r: r["result"]["proc_read_bytes"] / (1 << 20)),
                   child_rss_mib=mid(lambda r: r["result"]["max_child_rss_kib"] / 1024))


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    groups = [("screen + repeat", checked("screen", root) + checked("repeat", root)),
              ("order", checked("order", root))]
    for phase in ("overlap", "policy"):
        if (root / (phase + ".jsonl")).is_file():
            groups.append((phase, checked(phase, root)))
    for label, rows in groups:
        print(label)
        for r in summary(rows):
            print(*r.values())
