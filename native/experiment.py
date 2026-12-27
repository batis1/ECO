"""Select query mixes before measurement. The engine never receives oracle answers."""
from collections import defaultdict
from pathlib import Path
import argparse
import csv
import hashlib
import json
import os
import random
import statistics
import subprocess
import time

import numpy as np

HERE = Path(__file__).resolve().parent
TRAIN = ("Hadoop", "OpenSSH")
TEST = ("BGL", "Spark")
MODES = "DIGAPBH"


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_inputs(root, name):
    path = root/(name+".json")
    meta = json.loads(path.read_text())
    for a in meta["archives"]:
        if digest(root/name/a["path"])!=a["sha256"]:
            raise ValueError("archive changed")
    oracle=root/(name+".oracle")
    if digest(oracle)!=meta["oracle_sha256"]:
        raise ValueError("oracle changed")
    data=np.memmap(oracle,dtype="<u4",mode="r",shape=(meta["rows"],2))
    return meta,data


def generate(data, seed):
    rng=random.Random(seed)
    n=len(data)
    for width in (256,4096,32768,131072,524288,n):
        for j in range(24):
            w=min(n,width)
            lo=rng.randrange(n-w+1)
            a=rng.randrange(lo,lo+w)
            event,size=map(int,data[a])
            size=(size,size+1,64,128,size,0)[j%6]
            yield dict(lo=lo+1,hi=lo+w,event=event,size=size)


def oracle(data,q):
    view=data[q["lo"]-1:q["hi"]]
    return int(np.count_nonzero((view[:,0]==q["event"]) & (view[:,1]>=q["size"])))


def prepare(root,dest,name,seed):
    meta,data=read_inputs(root,name)
    cases=list(generate(data,seed))
    answers=[oracle(data,q) for q in cases]
    for kind,value in [("meta",meta),("queries",cases),("answers",answers)]:
        with (dest/f"{name}.{kind}.json").open("x") as f:
            json.dump(value,f)
    return digest(dest/f"{name}.queries.json")


def load(out,name,tag=""):
    def read(k):
        return json.loads((out/f"{name}.{k}.json").read_text())
    cases,answers=read("queries"),read("answers")
    groups=defaultdict(list)
    plans={}
    candidates={}
    seen=set()
    with (out/f"{name}{tag}.csv").open() as f:
        for rep,j,m,chosen,k,v,ns in csv.reader(f):
            rep,j,k,v,ns=map(int,(rep,j,k,v,ns))
            if (rep,j,m) in seen or rep not in range(-1,9) or not 0<=j<len(cases) or m not in MODES:
                raise ValueError("malformed timing")
            seen.add((rep,j,m))
            if v!=answers[j] or ns<0 or k!=candidates.setdefault(j,k):
                raise ValueError(("wrong answer",name,j,m,v,answers[j]))
            if plans.setdefault((j,m),chosen)!=chosen:
                raise ValueError("unstable plan")
            if rep>=0:
                groups[j,m].append(ns)
    if len(seen)!=len(cases)*len(MODES)*10:
        raise ValueError("incomplete run")
    return [dict(q,k=candidates[i],answer=answers[i],plans={m:plans[i,m] for m in MODES},
                 t={m:statistics.median(groups[i,m]) for m in MODES}) for i,q in enumerate(cases)]


def run(root,binary,dest,name,model,tag=""):
    timing=dest/f"{name}{tag}.csv"
    with timing.open("x") as f:
        result=subprocess.run([binary,root/(name+".json"),dest/f"{name}.queries.json",model],
                              stdout=f,stderr=subprocess.PIPE,text=True)
    if result.returncode:
        raise RuntimeError((result.returncode,result.stderr[-800:]))
    metrics=json.loads(result.stderr.splitlines()[-1])
    (dest/f"{name}{tag}.metrics.json").write_text(json.dumps(metrics))
    print(name,tag,len(load(dest,name,tag)),metrics,flush=True)


def fit(root,out):
    samples=[]
    for name in TRAIN:
        _,data=read_inputs(root,name)
        for q in load(out,name):
            if q["plans"]["I"]=="M":
                continue
            positions=np.flatnonzero(data[:,0]==q["event"])
            a,b=np.searchsorted(positions,[q["lo"]-1,q["hi"]])
            if b-a!=q["k"]:
                raise ValueError("positions mismatch")
            begin,end=int(a//256),int((b+255)//256)
            n=min(12,end-begin)
            good=0
            for j in range(n):
                p=(begin+((2*j+1)*(end-begin))//(2*n))*256
                lengths=data[positions[p:p+256],1]
                good+=int(lengths.min()>=q["size"] or lengths.max()<q["size"])
            samples.append(dict(q,w=q["hi"]-q["lo"]+1,resolved=good/n))
    def dense_fit(rows,offsets):
        def loss(pair):
            ratio,offset=pair
            return sum(q["t"]["D" if ratio*q["w"]<=q["k"]+offset else "I"] for q in rows)
        return min(((r/20,o) for r in range(1,22) for o in offsets),key=loss)
    def hybrid_loss(pair):
        ratio,minimum=pair
        return sum(q["t"]["B" if q["k"]>=minimum and q["resolved"]>=ratio else "P"] for q in samples)
    hybrid=min(((r/12,k) for r in range(1,14) for k in [256,1024,4096,16384]),key=hybrid_loss)
    bins=[dense_fit([q for q in samples if low<q["w"]<=high],[0,-64,64,-256,256])
          for low,high in [(0,8192),(8192,131072),(131072,2**32)]]
    return dict(bins=bins,hybrid=hybrid,global_ratio=dense_fit(samples,[0])[0])


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("stage",choices=["train","test","audit"])
    for a in ("root","binary","out"):
        ap.add_argument(a,type=Path)
    args=ap.parse_args()
    root,binary,out=args.root,args.binary,args.out
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    policy=out/"model.json"
    if args.stage=="train":
        out.mkdir()
        query_hashes={name:prepare(root,out,name,39911+i) for i,name in enumerate(TRAIN+TEST)}
        for name in TRAIN:
            run(root,binary,out,name,HERE/"seed.json")
        rule=fit(root,out)
        rule["global"]=rule.pop("global_ratio")
        print(rule,flush=True)
        rule.update(binary=digest(binary),queries=query_hashes,driver=digest(Path(__file__)))
        policy.write_text(json.dumps(rule,indent=2))
    else:
        lock=json.loads(policy.read_text())
        if lock["binary"]!=digest(binary) or lock["driver"]!=digest(Path(__file__)):
            raise ValueError("code changed")
        for name in TEST:
            if lock["queries"][name]!=digest(out/f"{name}.queries.json"):
                raise ValueError("workload changed")
            meta,data=read_inputs(root,name)
            if args.stage=="test":
                run(root,binary,out,name,policy)
            else:
                for q in load(out,name):
                    if q["answer"]!=oracle(data,q):
                        raise ValueError("oracle changed")
                print(name,"verified")


if __name__=="__main__":
    main()
