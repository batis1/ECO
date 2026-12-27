"""Early stopping for one observable three-way classification, not root-cause inference."""
import json
from pathlib import Path
import random
import sys
from collections import Counter
from bench import process,enc,now,validate,cpu,io_read

def classify(p,r):
    return "quiet" if not p else "both" if r else "payment-only"

def main(clp,red,src,store,result):
    rows=[json.loads(l) for l in src.read_bytes().splitlines()]
    floor=min(r["timestamp"] for r in rows)
    tmax=max(r["timestamp"] for r in rows)
    rng=random.Random(613)
    ops=["short_circuit","fixed_counts","fused","native_distinct","routed_short","routed_fixed","summary"]
    # Exactly the same target in each arm. No injection time or classifier training.
    services=["paymentservice","redis"]
    with result.open("x") as out:
        for layout in ("mixed","service"):
            root=store/("171322-"+layout)
            arc=root/"archives"
            validate(arc,json.loads((root/"manifest.json").read_text()))
            metadata={}
            start=now()
            for shard in arc.iterdir():
                buf,_=process([clp,"s",arc,"*","--archive-id",shard.name,"--projection","container_name"])
                metadata[shard.name]={json.loads(l).get("container_name") for l in buf.splitlines()}
            catalog_wall=now()-start
            start=now()
            # General time-indexed summary with both features, independent of tested windows.
            buf,_=process([clp,"s",arc,'container_name: paymentservice OR container_name: redis',
                           "--projection","timestamp","container_name"])
            bucket=Counter((r["timestamp"],r["container_name"]) for r in map(json.loads,buf.splitlines()))
            summary_path=root/"activity-summary.json"
            summary_path.write_text(enc([[t,s,c] for (t,s),c in sorted(bucket.items())]))
            build_ns=now()-start
            # Same windows in both layouts, spanning rare hits, misses and dense traffic.
            for wi in range(18):
                lo=floor+int((tmax-floor)*wi/19)
                hi=lo+(1 if wi%2==0 else 60)
                truth=Counter(r.get("container_name") for r in rows if lo<=r["timestamp"]<hi)
                expected=classify(*(truth[s] for s in services))
                for rep in range(2):
                    modes=ops.copy()
                    rng.shuffle(modes)
                    for mode in modes:
                        calls=[]
                        rd=io_read()
                        c=cpu()
                        started=now()
                        scope=f"(timestamp >= {lo} AND timestamp < {hi})"
                        if mode=="summary":
                            counts=Counter()
                            for t,s,n in json.loads(summary_path.read_bytes()):
                                if lo<=t<hi: counts[s]+=n
                            verdict=classify(*(counts[s] for s in services))
                        elif mode=="native_distinct":
                            b,m=process([clp,"s",arc,scope+" AND (container_name: paymentservice OR container_name: redis)",
                                         "--unique","container_name"])
                            present={json.loads(l)["value"] for l in b.splitlines()}
                            calls.append(m)
                            verdict=classify(*(s in present for s in services))
                        elif mode=="fused":
                            predicates=[{"container_name":s} for s in services]
                            b,m=process([red,enc(predicates),clp,"s",arc,scope+" AND (container_name: paymentservice OR container_name: redis)",
                                         "--projection","container_name"])
                            calls.append(m)
                            verdict=classify(*json.loads(b)["counts"])
                        else:
                            counts=[0,0]
                            for i,s in enumerate(services):
                                allowed=[a for a,d in metadata.items() if s in d]
                                flags=["--archive-id",allowed[0]] if mode.startswith("routed") and len(allowed)==1 else []
                                b,m=process([clp,"s",arc,scope+" AND container_name: "+s,*flags,"--count"])
                                calls.append(dict(**m,eligible_archives=len(allowed),scoped=bool(flags)))
                                counts[i]=sum(json.loads(l)["count"] for l in b.splitlines())
                                if i==0 and not counts[i] and mode in ("short_circuit","routed_short"): break
                            verdict=classify(*counts)
                        wall=now()-started
                        row=dict(window=wi,lo=lo,hi=hi,rep=rep,mode=mode,layout=layout,wall_ns=wall,cpu_s=cpu()-c,
                                 charged_read_bytes=io_read()-rd,expected=expected,decision=verdict,pass_match=verdict==expected,
                                 calls=calls,catalog_build_ns=catalog_wall,summary_build_ns=build_ns,summary_bytes=summary_path.stat().st_size)
                        out.write(enc(row)+"\n")
            validate(arc,json.loads((root/"manifest.json").read_text()))
if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
