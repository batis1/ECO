"""Small factorial mechanism check. Synthetic windows never enter fault scoring."""
import json,os,sys,time,subprocess
from pathlib import Path
from campaign import kv,devices,release,probe

def truth(window,shard,n,offset):
    return tuple(bool((window+shift)%8<n) != bool(shard) for shift in (0,offset))
def child(clp,loc,ids,n,offset,early):
    calls=0
    for w in range(8):
        seen=set()
        for aid in ids:
            raw=subprocess.check_output([clp,"s",loc/"archives",f"w: w{w} AND tag: k{n}x{offset}","--archive-id",aid,"--unique","feat"])
            seen.update(json.loads(l)["value"] for l in raw.splitlines())
            calls+=1
            if early and {"a","b"}<=seen:break
        assert {"a","b"}<=seen
    print(json.dumps(dict(calls=calls,correct=8)))
def main(clp,loc,out):
    loc.mkdir()
    a=loc/"archives"
    a.mkdir()
    ids=[]
    for shard in range(2):
        p=loc/f"rows{shard}"
        with p.open("w") as f:
            for w in range(8):
                for n in (2,4,6):
                    for off in (0,2,4):
                        for label,v in zip(("a","b"),truth(w,shard,n,off)):
                            print(json.dumps(dict(w=f"w{w}",tag=f"k{n}x{off}",feat=label if v else "z")),file=f)
        old=set(a.iterdir())
        subprocess.run([clp,"c","--single-file-archive",a,p],check=True)
        ids.append((set(a.iterdir())-old).pop().name)
    parent=Path("/sys/fs/cgroup")/("triage-corr-"+str(os.getpid()))
    parent.mkdir()
    try:
        (parent/"cgroup.subtree_control").write_text("+memory +cpu +io")
        with out.open("x") as f:
            import itertools,random
            order=list(itertools.product((2,4,6),(0,2,4),(False,True)))
            random.Random(42).shuffle(order)
            for n,offset,early in order:
                cg=parent/"trial"
                cg.mkdir()
                try:
                    (cg/"memory.max").write_text(str(96<<20))
                    (cg/"memory.swap.max").write_text("0")
                    (cg/"cpu.max").write_text("100000 100000")
                    def join():
                        (cg/"cgroup.procs").write_text(str(os.getpid()))
                        os.sched_setaffinity(0,[min(os.sched_getaffinity(0))])
                    probe(loc,True)
                    t=time.perf_counter_ns()
                    r=subprocess.run([sys.executable,__file__,"child",clp,loc,*ids,str(n),str(offset),str(int(early))],capture_output=True,preexec_fn=join,timeout=30)
                    joint=sum(all(truth(w,0,n,offset)) for w in range(8))/8
                    p=n/8
                    print(json.dumps(dict(first_shard_marginal=p,correlation=(joint-p*p)/(p*(1-p)),joint=joint,early=early,
                        wall_ms=(time.perf_counter_ns()-t)/1e6,cpu_ms=kv(cg/"cpu.stat")["usage_usec"]/1000,
                        peak_bytes=int((cg/"memory.peak").read_text()),result=json.loads(r.stdout) if not r.returncode else None,error=r.stderr.decode()[-500:])),file=f,flush=True)
                finally:release(cg)
    finally:parent.rmdir()
if __name__=="__main__":
    if sys.argv[1]=="child":child(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4:6],int(sys.argv[6]),int(sys.argv[7]),int(sys.argv[8]))
    else:main(*map(Path,sys.argv[1:]))
