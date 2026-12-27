"""Stratified tables and figures from actual measured rows only."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"results"
def read(p):
    return [json.loads(l) for l in (root/p).read_text().splitlines()]
def group(rows,keys):
    d=defaultdict(list)
    for r in rows: d[tuple(r[k] for k in keys)].append(r)
    return d
def table(name,rows):
    with (root/name).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def main():
    r=read("campaign/trials.jsonl")
    g=read("gate-final.jsonl")
    fields=["size","layout","case","cache","mode"]
    summaries=[]
    for k,vals in group(r,fields).items():
        ok=[v for v in vals if v["status"]=="ok"]
        summaries.append(dict(**dict(zip(fields,k)),ok=len(ok),failed=len(vals)-len(ok),
                              median_ms=median(v["wall_ns"]/1e6 for v in ok) if ok else None,
                              median_cpu_ms=median(v["cpu_s"]*1e3 for v in ok) if ok else None))
    table("baseline-summary.csv",summaries)
    s=[]
    for (layout,mode),vs in group(g,["layout","mode"]).items():
        s.append(dict(layout=layout,mode=mode,trials=len(vs),wrong=sum(not v["pass_match"] for v in vs),
                      median_ms=median(v["wall_ns"]/1e6 for v in vs),
                      mean_ms=sum(v["wall_ns"]/1e6 for v in vs)/len(vs),
                      cpu_ms=median(v["cpu_s"]*1000 for v in vs),
                      mean_calls=sum(len(v["calls"]) for v in vs)/len(vs)))
    table("decision-summary.csv",s)
    fig,(ax,bx)=plt.subplots(1,2,figsize=(12,5.2),layout="constrained")
    labels=["sequential","parallel","stream_fused","stream_broad","summary"]
    for n,layout in enumerate(["mixed","service"]):
        ds=[next(x["median_ms"] for x in summaries if x["size"]==171322 and x["layout"]==layout and x["case"]=="mixed" and x["cache"]=="primed" and x["mode"]==m) for m in labels]
        ax.barh([i+.36*n for i in range(len(labels))],ds,.33,label=layout,color=["#176b76","#be683f"][n])
    ax.set_yticks([i+.18 for i in range(len(labels))],["Sequential counts","Parallel counts","Streaming fused","Streaming broad","Summary lookup"])
    ax.set(xlabel="Median elapsed time (ms)",title="Four exact counts · primed files")
    labels=["fixed_counts","short_circuit","native_distinct","routed_short","summary"]
    for n,layout in enumerate(["mixed","service"]):
        ds=[next(v["median_ms"] for v in s if v["layout"]==layout and v["mode"]==m) for m in labels]
        bx.barh([i+.36*n for i in range(len(labels))],ds,.33,label=layout,color=["#176b76","#be683f"][n])
    bx.set_yticks([i+.18 for i in range(len(labels))],["Fixed counts","Short circuit","One distinct query","Routed short circuit","Summary lookup"])
    bx.set(xlabel="Median elapsed time (ms)",title="Three-way activity decision · 18 windows")
    for a in (ax,bx):
        a.invert_yaxis()
        a.spines[["right","top"]].set_visible(False)
        a.legend(frameon=False,title="Archive layout")
    fig.suptitle("One RE2 incident · storage layouts compared on identical records")
    fig.savefig(root/"measured-baselines.png",dpi=155)
if __name__=="__main__":
    main()
