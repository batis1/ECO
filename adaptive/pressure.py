"""One additional pass in a 96 MiB Linux cgroup. Record reused-session high-water mark."""
import json
import os
from pathlib import Path
import random
import sys

from benchmark import TEST
from optimizer import Query, Snapshot


def main(root, clp, dest):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::")[1].lstrip("/")
    def read(key):
        return int((group / ("memory."+key)).read_text())
    if read("max") != 96 << 20 or read("swap.max") != 0:
        raise RuntimeError("expected a 96 MiB scope with no swap")
    rule = json.loads((root/"results/policy.json").read_text())["rule"]
    rng = random.Random(4738)
    with dest.open("x") as f:
        for name in TEST:
            db = Snapshot(root/name, clp)
            jobs = []
            for path in (root, root/"stress-data"):
                answers = json.loads((path/(name+".answers")).read_text())
                for q in json.loads((path/(name+".queries")).read_text()):
                    jobs.append((q, answers[q["id"]]))
            rng.shuffle(jobs)
            for q, truth in jobs:
                methods = ["adaptive", "native"]
                rng.shuffle(methods)
                db.check()
                for method in methods:
                    r = db.execute(Query.parse(q),method,rule)
                    if r["value"] != truth:
                        raise RuntimeError("incorrect count")
                    r.update(dataset=name, method=method, qid=q["id"], max_bytes=read("max"),
                             swap_bytes=read("swap.max"), scope_peak=read("peak"))
                    print(json.dumps(r),file=f,flush=True)
                db.check()
            print(name,len(jobs),read("peak"),flush=True)
    print((group/"memory.events").read_text())


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
