"""Printable checks of measurement coverage, variability and cost."""
from pathlib import Path
from collections import Counter
import json,sys
import pandas as pd
from analysis import read
def main(d):
    x=pd.read_csv(d/"physical.csv")
    raw=read(d/"trials.jsonl")
    base=x.query("split=='test' and cores==1 and concurrency==1 and width==6 and kind=='error' and not warm and repeat==0")
    q=base.query("layout=='small-mixed'")
    print(q[["mode","contract","ok","elapsed_ms","cpu_ms","peak_mib","device_read"]].round(1).to_string(index=False))
    print("failures",Counter((r["exit"],bool(r["memory_events"]["oom_kill"]),bool("deadline" in r["error"])) for r in raw))
    print("pre resident excluding warm",x.query("not warm").pre_resident.describe().to_dict())
    print("warm",x.query("warm").groupby("layout")[["pre_resident","post_resident"]].max().to_dict())
    print("full warmups that failed",sum(r["warm"] and r["warm_status"]!=0 for r in raw))
    print("2 CPU small presence",x.query("layout=='small-mixed' and cores==2")[["mode","concurrency","ok","elapsed_ms","cpu_ms","wait_ms"]].round(1).to_string(index=False))
    a=base.query("contract=='presence' and ok")
    b=x.query("repeat==1 and ok").merge(a,on=["mode","layout"])
    print("replicate / initial range",len(b),(b.elapsed_ms_x/b.elapsed_ms_y).agg(["min","median","max"]).to_dict())
    print("catalog read+parse ms per batch",x[x.ok].meta_ms.agg(["min","median","max"]).to_dict())
    print("controlled",[(r["first_shard_marginal"],r["correlation"],r["result"]) for r in read(d/"correlation.jsonl") if r["early"]])
    audit=json.loads((d/"audit.json").read_text())
    for k in ("campaign/trials.jsonl","gate-final.jsonl"):
        for typ in ("old","new"):
            print(k,typ,[(a["layout"],a["mode"],round(a["median_ms"],2)) for a in audit[k][typ]])
    print("frontier",pd.read_csv(d/"frontier.csv").query("layout=='small-mixed'").to_string(index=False))
    print("physical sizes",[ (y["layout"],sum(a["size"] for a in y["archives"])) for y in read(d/"layouts.jsonl")])
if __name__=="__main__":main(Path(sys.argv[1]))
