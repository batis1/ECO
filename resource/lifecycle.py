"""Rebuild scope catalog and summaries under the online cgroup limits."""
import json,os,subprocess,sys,time
from pathlib import Path
from collections import Counter,defaultdict
from campaign import probe,devices,kv,release

def build(clp,loc,method,out):
    old=json.loads((loc/"catalog.json").read_text())
    truth=json.loads((loc/"summary.json").read_text())
    acc=defaultdict(Counter)
    seen=set()
    durations=[]
    elapsed=time.perf_counter_ns
    start=elapsed()
    for entry in old if method!="full" else [None]:
        t=elapsed()
        args=[clp,"s",loc/"archives","NOT cid: ambient"]
        if entry:args.extend(["--archive-id",entry["id"]])
        key="container_name" if method=="catalog" else "mark"
        cmd=args+["--projection","cid",key]
        own=defaultdict(set)
        with subprocess.Popen(cmd,stdout=subprocess.PIPE) as child:
            for line in child.stdout:
                row=json.loads(line)
                if method=="catalog":own[row["cid"]].add(row[key])
                else:acc[row["cid"]][row[key]]+=1
            if child.wait():raise RuntimeError("CLP scan failed")
        if method=="catalog":
            assert {k:sorted(v) for k,v in own.items()}==entry["owners"]
        if entry:seen.add(entry["hash"])
        if method!="catalog":
            tmp=out/"staged"
            with tmp.open("w") as f:
                json.dump({"counts":acc,"seen":sorted(seen)},f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,out/"snapshot")
        durations.append((elapsed()-t)/1e6)
    if method!="catalog":assert acc==truth
    print(json.dumps(dict(wall_ms=(elapsed()-start)/1e6,shard_ms=durations)))

def main(clp,root,out):
    group=Path("/sys/fs/cgroup")/("triage-prep-"+str(os.getpid()))
    group.mkdir()
    try:
        with (out/"lifecycle.jsonl").open("x") as f:
            for loc in sorted(root.glob("*/catalog.json")):
                loc=loc.parent
                for method in ("catalog","full","incremental"):
                    cg=group/"trial"
                    (group/"cgroup.subtree_control").write_text("+memory +cpu +io")
                    cg.mkdir()
                    try:
                        (cg/"memory.max").write_text(str(96<<20))
                        (cg/"memory.swap.max").write_text("0")
                        (cg/"cpu.max").write_text("100000 100000")
                        def join():
                            (cg/"cgroup.procs").write_text(str(os.getpid()))
                            os.sched_setaffinity(0,[min(os.sched_getaffinity(0))])
                        pre=probe(loc,True)
                        r=subprocess.run([sys.executable,__file__,"child",clp,loc,method,out],capture_output=True,preexec_fn=join,timeout=90)
                        print(json.dumps(dict(layout=loc.name,method=method,exit=r.returncode,error=r.stderr.decode()[-800:],
                            result=json.loads(r.stdout) if r.returncode==0 else None,pre_resident=pre,
                            peak_bytes=int((cg/"memory.peak").read_text()),cpu_ms=kv(cg/"cpu.stat")["usage_usec"]/1000,
                            device=devices(cg/"io.stat"),events=kv(cg/"memory.events"))),file=f,flush=True)
                    finally:release(cg)
    finally:group.rmdir()
if __name__=="__main__":
    if sys.argv[1]=="child":build(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],Path(sys.argv[5]))
    else:main(*map(Path,sys.argv[1:]))
