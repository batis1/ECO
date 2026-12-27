"""Secondary sensitivity test. No refitting. Sample events by observed row frequency."""
from collections import defaultdict
import json
import os
from pathlib import Path
import random
import sys

from benchmark import METHODS, TEST, trial
from optimizer import sha
from prepare import rows

SEED = 817334
HERE = Path(__file__).resolve().parent


def construct(root, work, name):
    source = root / (name+".zip")
    meta = json.loads((root / name / "manifest.json").read_text())
    if sha(source) != meta["source"]:
        raise ValueError("source changed")
    rng = random.Random(SEED + sum(map(ord, name)))
    data = [(row["event"], row["size"]) for row in rows(source, name)]
    n = len(data)
    truth, tasks = {}, []
    for j in range(24):
        anchor = rng.randrange(n)
        event, size = data[anchor]
        fraction = (0.01, 0.25, 0.50, 1.0)[j%4]
        length = max(1, int(n*fraction))
        start = rng.randint(max(0,anchor-length+1), min(n-length,anchor))
        stop = start+length
        threshold = 0 if (j//4)%2 == 0 else size
        qid = f"r{j}"
        truth[qid] = sum(key==event and b>=threshold for key,b in data[start:stop])
        tasks.append(dict(id=qid,event=event,lo=start+1,hi=stop,min_size=threshold,
                          frequency="occurrence",width=fraction))
    (work/name).symlink_to(root/name, target_is_directory=True)
    (work/(name+".queries")).write_text(json.dumps(tasks))
    (work/(name+".answers")).write_text(json.dumps(truth))


def main(root, clp, dest):
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    lock = json.loads((root/"results/policy.json").read_text())
    if any(sha(HERE/p)!=h for p,h in lock["code"].items()):
        raise ValueError("code changed since calibration")
    dest.mkdir()
    work = dest.parent/"stress-data"
    work.mkdir()
    for name in TEST:
        construct(root, work, name)
    for name in TEST:
        trial(work, clp, name, dest, METHODS, lock["rule"])


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
