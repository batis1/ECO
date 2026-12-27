"""Check the shipped counts and compute paired comparisons without CLP."""
import csv
import hashlib
import json
from pathlib import Path
from statistics import median
from collections import Counter
import experiment as exp
from validation import NAMES, MODES, RUNS

HERE = Path(__file__).parent
V = HERE/"validation"


def audit():
    lock=json.loads((V/"lock.json").read_text())
    assert lock["methods"]==MODES and lock["runs"]==RUNS
    for name,h in lock["compiler_sources"].items():
        assert exp.digest(HERE/name)==h
    assert exp.digest(HERE/"validation.py")==lock["driver"]
    assert exp.digest(HERE/"initial/model.json")==lock["model"]
    results=[]
    for name in NAMES:
        if name!="Thunderbird":
            assert (V/f"{name}.queries.json").read_bytes()==(HERE/f"initial/{name}.queries.json").read_bytes()
        exp.MODES=MODES
        times=[]
        for i in range(RUNS):
            rows=exp.load(V,name,f"-{i}")
            assert len(rows)==144
            times.append({m:sum(q["t"][m] for q in rows)/1e6 for m in MODES})
        totals={m:median(t[m] for t in times) for m in MODES}
        best=min("PBCS",key=totals.get)
        metrics=[json.loads((V/f"{name}-{i}.metrics.json").read_text()) for i in range(RUNS)]
        results.append(dict(data=name,rows=metrics[0]["rows"],**totals,best=best,
                            ratio=totals[best]/totals["T"],wins=sum(t["T"]<t[best] for t in times),
                            arrays_mib=metrics[0]["arrays"]/1048576,
                            setup_s=median(m["read_s"]+m["build_s"] for m in metrics),
                            short_circuits=sum(q["plans"]["T"]=="M" for q in rows)))
    exp.MODES="DIGAPBH"
    for name in ("Hadoop","OpenSSH","BGL","Spark"):
        assert len(exp.load(HERE/"initial",name))==144
    return results


if __name__=="__main__":
    rows=audit()
    with (HERE/"summary.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)
