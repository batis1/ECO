"""Evaluate archived observations and a fresh reproduction without pooling timings."""
from pathlib import Path
from collections import Counter,defaultdict
import json,statistics,sys

def rows(path):return [json.loads(x) for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
def canonical(o):return json.dumps(o,sort_keys=True)
def summary(rs):
    data=defaultdict(list)
    for r in rs:data[(r.get("layout","?"),r["mode"])].append(r)
    return [dict(layout=k[0],mode=k[1],n=len(g),median_ms=statistics.median(r["wall_ns"]/1e6 for r in g),
                 mean_cpu_ms=statistics.mean(r["cpu_s"]*1000 for r in g),
                 rejected=sum(r.get("status","ok")!="ok" or r.get("pass_match",True)==False for r in g))
            for k,g in sorted(data.items())]
def main(base):
    re=base/"resource/reproduction/rerun"
    out={}
    for name,keys in [("campaign/trials.jsonl",["size","layout","case","rep","lo","hi","mode","features","counts","status","cache","startup_sensitivity_ms"]),
                      ("gate-final.jsonl",["layout","mode","window","lo","hi","rep","decision","expected","pass_match"]),
                      ("memory.jsonl",["mode","counts"])]:
        left,right=rows(base/name),rows(re/name)
        def bag(r):return Counter(canonical({k:x[k] for k in keys}) for x in r)
        a,b=bag(left),bag(right)
        out[name]=dict(n=len(left),rerun=len(right),original_only=sum((a-b).values()),rerun_only=sum((b-a).values()))
        if name=="memory.jsonl":out[name].update(old=left,new=right)
        else:out[name].update(old=summary(left),new=summary(right))
    out["exploratory"]={k:dict(n=len(rows(base/k)),summaries=summary(rows(base/k))) for k in ["pilot/trials.jsonl","gate.jsonl","trials.jsonl"]}
    out["manifests"]=[]
    for p in (base/"campaign").glob("*manifest.json"):
        a=json.loads(p.read_text());b=json.loads((re/"campaign"/p.name).read_text())
        out["manifests"].append(dict(name=p.name,rows=a["rows"],source_matches=a["source_content"]==b["source_content"],
            nfiles=[len(x["files"]) for x in (a,b)],compressed_bytes=[sum(x["sizes"].values()) for x in (a,b)]))
    a,b=[json.loads((p/"checks.json").read_text()) for p in (base,re)]
    out["checks"]=dict(same=a["checks"]==b["checks"],n=len(a["checks"]),same_controlled_predictions=
        [x["prediction"] for x in a["controlled"]]==[x["prediction"] for x in b["controlled"]])
    out["startup"]=[json.loads((p/"campaign/startup.json").read_text()) for p in (base,re)]
    out["upstream"]=[json.loads(p.read_text()) for p in (base/"upstream/score.json",base/"resource/reproduction/upstream/score.json")]
    (base/"resource/audit.json").write_text(json.dumps(out,indent=2))
if __name__=="__main__":main(Path(sys.argv[1]))
