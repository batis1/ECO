"""Freeze the second-stage comparison before measuring the new application."""
from pathlib import Path
import json
import os
import sys

import experiment as exp

NAMES = ("BGL","Spark","Thunderbird")
MODES = "PBHCST"
SEEDS = (39913,39914,39915)
RUNS = 5


def main(root,binary,out,stage):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    exp.MODES = MODES
    model=Path(__file__).parent/"initial/model.json"
    lock=dict(binary=exp.digest(binary),model=exp.digest(model),driver=exp.digest(Path(__file__)),
              methods=MODES,names=list(NAMES),runs=RUNS,seeds=list(SEEDS),
              compiler_sources={p:exp.digest(Path(__file__).parent/p) for p in
                                ("Triage.cpp","Triage.hpp","main.cpp","experiment.py")})
    if stage=="freeze":
        out.mkdir()
        (out/"lock.json").write_text(json.dumps(lock,indent=2))
        return
    if json.loads((out/"lock.json").read_text())!=lock:
        raise ValueError("changed implementation or experiment")
    for i,name in enumerate(NAMES):
        if name!=stage:
            continue
        exp.prepare(root,out,name,SEEDS[i])
        metrics=[]
        for rep in range(RUNS):
            exp.run(root,binary,out,name,model,f"-{rep}")


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
