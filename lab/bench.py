"""Run a bounded Linux retrieval campaign. No case labels or onset are inputs."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random
import re
import resource
import subprocess
import tempfile
import time

now=time.perf_counter_ns
F=[{"container_name":"redis"},{"message":"request started"},
   {"container_name":"frontend","message":"request started"},{"container_name":"currencyservice"}]

def enc(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def files(d):
    return {str(p.relative_to(d)):sha(p) for p in sorted(d.rglob("*")) if p.is_file()}

def inventory(d):
    return {str(p.relative_to(d)):p.stat().st_size for p in d.rglob("*") if p.is_file()}

def condition(f):
    if not f or any(k not in ("container_name","message") or not re.fullmatch(r"[A-Za-z0-9 _-]+",v) for k,v in f.items()):
        raise ValueError("unsupported exact literal")
    return "("+" AND ".join(f'{k}: "{v}"' for k,v in f.items())+")"

def oracle(rows,features,lo,hi):
    return [sum(all(r.get(k)==v for k,v in f.items()) for r in rows if lo<=r["timestamp"]<hi) for f in features]

def build(clp,root,rows,layout):
    arc=root/"archives"
    arc.mkdir(parents=True)
    groups=defaultdict(list)
    for idx,r in enumerate(rows):
        key=(r.get("container_name") or "_") if layout=="service" else idx%2
        groups[key].append(r)
    for part in groups.values():
        with tempfile.NamedTemporaryFile("w",suffix=".jsonl") as tmp:
            tmp.writelines(enc(r)+"\n" for r in part)
            tmp.flush()
            subprocess.run([clp,"c",arc,tmp.name],check=True,capture_output=True,timeout=90)
    manifest=dict(schema=1,layout=layout,rows=len(rows),files=files(arc),sizes=inventory(arc),
                  source_content=hashlib.sha256("".join(enc(r)+"\n" for r in rows).encode()).hexdigest())
    (root/"manifest.json").write_text(enc(manifest))
    return arc,manifest

def validate(arc,manifest):
    if files(arc)!=manifest["files"]:
        raise ValueError("incomplete or changed sealed archive")

def process(args,data=None):
    # GNU time tracks this executable; child output is consumed before reduction.
    with tempfile.NamedTemporaryFile() as tf:
        cmd=["/usr/bin/time","-f","%M %U %S","-o",tf.name,*args]
        start=now()
        r=subprocess.run(cmd,input=data,capture_output=True,timeout=60)
        wall=now()-start
        if r.returncode:
            raise RuntimeError(f"child exit {r.returncode}: {r.stderr.decode(errors='replace')[:200]}")
        rss,user,sys=Path(tf.name).read_text().split()
        return r.stdout,dict(process_wall_ns=wall,maxrss_kib=int(rss),cpu_s=float(user)+float(sys))

def io_read():
    try:
        return int(dict(line.split(":") for line in Path("/proc/self/io").read_text().splitlines())["read_bytes"])
    except (OSError,KeyError):
        return None

def cpu():
    return sum(getattr(resource.getrusage(w),k) for w in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN) for k in ("ru_utime","ru_stime"))

def execute(clp,red,arc,manifest,fs,lo,hi,mode,summary,delay):
    started=now()
    c0=cpu()
    rd=io_read()
    meta=now()
    # Content hashes verified at sealing and campaign end; cheap checks per run.
    if inventory(arc)!=manifest["sizes"]:
        raise ValueError("incomplete archive")
    metadata_ns=now()-meta
    planning=now()
    predicates=[condition(f) for f in fs]
    scope=f"(timestamp >= {lo} AND timestamp < {hi})"
    key=hashlib.sha256(enc([manifest["source_content"],fs,lo,hi]).encode()).hexdigest()
    projection=sorted(set().union(*(f.keys() for f in fs)))
    planning_ns=now()-planning
    def search(q,opts):
        if delay:
            time.sleep(delay)
        return process([clp,"s",arc,q,*opts])
    spans=[]
    reducer=None
    reduce_ns=None
    if mode in ("individual","sequential","parallel"):
        def one(q):
            buf,rs=search(scope+" AND "+q,["--count"])
            items=[json.loads(s) for s in buf.splitlines()]
            ids=[x["archive_id"] for x in items]
            if len(ids)!=len(set(ids)) or any(type(x["count"])!=int or x["count"]<0 for x in items):
                raise ValueError("invalid archive counts")
            return sum(x["count"] for x in items),rs
        if mode=="parallel":
            with ThreadPoolExecutor(max_workers=4) as ex:
                results=list(ex.map(one,predicates))
        else:
            results=[one(q) for q in predicates]
        counts,spans=map(list,zip(*results))
    elif mode=="summary":
        cached=json.loads(summary.read_bytes())
        if cached["key"]!=key:
            raise ValueError("stale summary")
        counts=cached["counts"]
    elif mode in ("stream_fused","stream_broad"):
        q=scope if mode=="stream_broad" else scope+" AND ("+" OR ".join(predicates)+")"
        if delay:
            time.sleep(delay)
        out,reducer=process([red,enc(fs),clp,"s",arc,q,"--projection",*projection])
        obj=json.loads(out)
        reducer.update({k:v for k,v in obj.items() if k!="counts"})
        counts=obj["counts"]
    else:
        q=scope if mode=="broad" else scope+" AND ("+" OR ".join(predicates)+")"
        buf,s=search(q,["--projection",*projection])
        spans=[s]
        out,reducer=process([red,enc(fs)],buf)
        obj=json.loads(out)
        counts,reduce_ns=obj["counts"],obj["reduce_ns"]
        if mode=="build_summary":
            summary.write_text(enc(dict(key=key,counts=counts)))
    end=now()
    after=io_read()
    return dict(counts=counts,wall_ns=end-started,cpu_s=cpu()-c0,metadata_ns=metadata_ns,
                plan_ns=planning_ns,clp=spans,reducer=reducer,reduce_ns=reduce_ns,
                candidate_archive_bytes=sum(manifest["sizes"].values()),charged_read_bytes=None if rd is None or after is None else after-rd,
                device_reads_independently_verified=None)

def advise(arc,kind):
    for f in arc.rglob("*"):
        if f.is_file():
            with f.open("rb") as h:
                if kind=="primed":
                    while h.read(65536): pass
                else:
                    os.posix_fadvise(h.fileno(),0,0,os.POSIX_FADV_DONTNEED)

def main():
    p=argparse.ArgumentParser()
    for name in ("clp","reducer","input","store","results"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    rows=[json.loads(s) for s in a.input.read_bytes().splitlines()]
    rng=random.Random(781)
    a.results.mkdir(parents=True,exist_ok=True)
    with (a.results/"trials.jsonl").open("x") as log:
        def save(obj):
            log.write(enc(obj)+"\n")
            log.flush()
        for size,layout in [(len(rows),"mixed"),(len(rows),"service"),(4096,"mixed")]:
            selected=rows[:size]
            root=a.store/(str(size)+"-"+layout)
            arc,m=build(a.clp,root,selected,layout)
            (a.results/(root.name+"-manifest.json")).write_text(enc(m))
            validate(arc,m)
            # Order-independent full multiset oracle, including all message payloads.
            recovered=subprocess.run([a.clp,"s",arc,"*"],capture_output=True,check=True,timeout=90).stdout
            assert Counter(enc(json.loads(s)) for s in recovered.splitlines())==Counter(map(enc,selected))
            start=min(r["timestamp"] for r in selected)
            hi=max(r["timestamp"] for r in selected)+1
            for tag,fs,lo,end,delay in [
                ("rare",F[:1],start,hi,0),("overlap",F[1:3],start,hi,0),
                ("mixed",F,start,hi,0),("window",F,start,start+max(1,(hi-start)//8),0),
                ("added-startup",F,start,hi,.015)]:
                expected=oracle(selected,fs,lo,end)
                summary=root/(tag+".summary")
                for rep in range(3):
                    cache="eviction-requested" if rep==0 else "primed"
                    modes=["individual" if len(fs)==1 else "sequential","parallel","fused","broad","summary","stream_fused","stream_broad"]
                    rng.shuffle(modes)
                    for mode in ["build_summary",*modes]:
                        advise(arc,cache)
                        row=dict(size=size,layout=layout,case=tag,n=len(fs),lo=lo,hi=end,features=fs,
                                 startup_sensitivity_ms=delay*1000,rep=rep,cache=cache,mode=mode)
                        try:
                            output=execute(a.clp,a.reducer,arc,m,fs,lo,end,mode,summary,delay)
                            row.update(output)
                            if output["counts"]!=expected:
                                raise ValueError(f"oracle mismatch {expected}")
                            row["status"]="ok"
                        except Exception as err:
                            row.update(status="failed",reason=str(err))
                        save(row)
            validate(arc,m)
        _,startup=process([a.clp,"s","--help"])
        (a.results/"startup.json").write_text(enc(startup))
if __name__=="__main__":
    main()
