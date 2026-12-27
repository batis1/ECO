"""Exploratory repartition after the registered near-cap scans exhausted memory."""
import json,os,sys,subprocess,tempfile,time
from pathlib import Path
from collections import defaultdict
from layout import digest
from campaign import run,marks
from policies import SERVICES

def main(clp,root,blind,manifest,dest,rawout):
    records=[json.loads(x) for x in manifest.read_text(encoding="utf-8-sig").splitlines()]
    ref=next(x for x in records if x["layout"]=="near-mixed")
    dest.mkdir()
    arc=dest/"archives"
    arc.mkdir()
    t=time.perf_counter()
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        p=[Path(tmp)/str(i) for i in range(32)]
        h=[x.open("wb") for x in p]
        for i,cut in enumerate(ref["background_prefix_bytes"]):
            with (root/f"background-{i}.jsonl").open("rb") as f:
                k=0
                while f.tell()<cut:
                    h[i+4*(k%8)].write(f.readline())
                    k+=1
        owners=[defaultdict(set) for _ in h]
        cases=sorted(blind.glob("*.jsonl"))
        assert [digest(x) for x in cases]==ref["blind_hashes"]
        for case in cases:
            with case.open("rb") as f:
                for i,l in enumerate(f):
                    idx=i%32
                    h[idx].write(l)
                    x=json.loads(l)
                    owners[idx][x["cid"]].add(x["container_name"])
        for x in h:x.close()
        catalog=[]
        for i,path in enumerate(p):
            old=set(arc.iterdir())
            subprocess.run([clp,"c","--single-file-archive",arc,path],check=True,stdout=subprocess.DEVNULL)
            new,=set(arc.iterdir())-old
            catalog.append(dict(id=new.name,size=new.stat().st_size,hash=digest(new),owners={k:sorted(v) for k,v in owners[i].items()}))
    (dest/"catalog.json").write_text(json.dumps(catalog))
    assert sum(z["size"] for z in catalog)+sum(z["size"] for row in records for z in row["archives"])<1<<30
    rawout.with_suffix(".manifest.json").write_text(json.dumps(dict(archives=catalog,source_layout="near-mixed",prepare_s=time.perf_counter()-t)))
    oracle=json.loads((root.parent/"near-mixed.oracle").read_text())
    cg=Path("/sys/fs/cgroup")/("triage-reshape-"+str(os.getpid()))
    cg.mkdir()
    try:
        (cg/"cgroup.subtree_control").write_text("+cpu +memory +io")
        with rawout.open("x") as f:
            for mode in ("unique","fused","seq","par","routed","early","hybrid"):
                spec=dict(cases=["i4","i5"],concurrency=1,kind="error",mode=mode,repeat=0,split="test",width=6,contract="presence")
                r=run(cg,clp,dest,spec,1,False)
                if r["result"]:r["correct"]=all(j["vector"]==[int(oracle[j["cid"]].get(m,0)>0) for m in marks(6,"error")] for j in r["result"]["jobs"])
                print(json.dumps(r),file=f,flush=True)
    finally:cg.rmdir()
if __name__=="__main__": main(*map(Path,sys.argv[1:]))
