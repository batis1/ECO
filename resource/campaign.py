"""Linux cgroup v2 benchmark supervisor. Only writes limits inside its own fresh cgroup."""
import collections,ctypes,hashlib,itertools,json,math,os,random,subprocess,sys,time
from pathlib import Path
from policies import marks,prepare

def kv(p):return {k:int(v) for k,v in (l.split() for l in p.read_text().splitlines())}
def release(cg):
    # A reaped worker may leave CLP descendants during OOM or deadline handling.
    (cg/"cgroup.kill").write_text("1")
    for _ in range(500):
        try:cg.rmdir();return
        except OSError as e:
            if e.errno!=16:raise
            time.sleep(.02)
    cg.rmdir()
def devices(p):
    if not p.exists():
        return {}
    return {s[0]:{k:int(v) for k,v in (x.split("=") for x in s[1:])} for s in (l.split() for l in p.read_text().splitlines())}
def resident(p):
    lib=ctypes.CDLL(None,use_errno=True)
    lib.mmap.restype=ctypes.c_void_p
    n=p.stat().st_size
    with p.open("rb") as f:
        addr=lib.mmap(None,ctypes.c_size_t(n),0,1,f.fileno(),0)
        if addr==ctypes.c_void_p(-1).value: raise OSError(ctypes.get_errno(),"mmap")
        pages=(n+4095)//4096
        v=(ctypes.c_ubyte*pages)()
        try:
            if lib.mincore(ctypes.c_void_p(addr),ctypes.c_size_t(n),v):raise OSError(ctypes.get_errno(),"mincore")
            return 4096*sum(x&1 for x in v)
        finally:lib.munmap(ctypes.c_void_p(addr),ctypes.c_size_t(n))

def probe(loc,evict=False):
    b=0
    for p in (loc/"archives").iterdir():
        if evict:
            with p.open("rb") as f:os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
        b+=resident(p)
    return b

def run(group,clp,loc,spec,cores,warm,*,limit_mib=96):
    cg=group/"trial"
    cg.mkdir()
    try:
        for k,v in {"memory.max":str(limit_mib<<20),"memory.swap.max":"0","cpu.max":f"{cores*100000} 100000","memory.oom.group":"1"}.items():
            (cg/k).write_text(v)
        available=sorted(os.sched_getaffinity(0))[:cores]
        def join():
            (cg/"cgroup.procs").write_text(str(os.getpid()))
            os.sched_setaffinity(0,available)
            os.setgroups([]);os.setgid(65534);os.setuid(65534)
        pre=probe(loc,True)
        cmd=[sys.executable,str(Path(__file__).with_name("worker.py")),json.dumps(dict(spec,loc=str(loc),clp=str(clp)))]
        def launch():
            t=time.perf_counter_ns()
            p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,preexec_fn=join,env=dict(
                TRIAGE_REDUCER=os.environ["TRIAGE_REDUCER"],PYTHONDONTWRITEBYTECODE="1",PATH="/usr/bin:/bin"))
            try:o,e=p.communicate(timeout=12)
            except subprocess.TimeoutExpired:
                (cg/"cgroup.kill").write_text("1");o,e=p.communicate();e+=b" deadline"
            return (time.perf_counter_ns()-t)/1e6,p.returncode,o,e
        warm_status=None
        if warm:
            warm_status=launch()[1]
            pre=probe(loc)
        before=kv(cg/"cpu.stat")
        io0=devices(cg/"io.stat")
        ms,code,o,e=launch()
        cpu=kv(cg/"cpu.stat")
        dev=devices(cg/"io.stat")
        return dict(spec,layout=loc.name,cores=cores,affinity=available,warm=warm,warm_status=warm_status,
            max_bytes=int((cg/"memory.max").read_text()),cpu_max=(cg/"cpu.max").read_text().strip(),elapsed_ms=ms,
            cpu_ms=(cpu["usage_usec"]-before["usage_usec"])/1000,throttled_us=cpu["throttled_usec"]-before["throttled_usec"],
            peak_bytes=int((cg/"memory.peak").read_text()),memory_events=kv(cg/"memory.events"),
            device_read_bytes={d:v["rbytes"]-io0.get(d,{}).get("rbytes",0) for d,v in dev.items()},
            pre_resident=pre,post_resident=probe(loc),exit=code,error=e.decode(errors="replace")[-800:],
            result=json.loads(o) if code==0 else None)
    finally:
        release(cg)

def main(clp,root,out):
    out.mkdir(exist_ok=True)
    grp=Path("/sys/fs/cgroup")/("archive-triage-"+str(os.getpid()))
    grp.mkdir()
    try:
        (grp/"cgroup.subtree_control").write_text("+io +memory +cpu")
        layouts=sorted(p for p in root.iterdir() if (p/"catalog.json").exists())
        assert len(layouts)==7 and sum(p.stat().st_size for loc in layouts for p in (loc/"archives").iterdir())<=1<<30
        with (out/"preparation.jsonl").open("x") as f:
            for loc in layouts:
                f.write(json.dumps(prepare(clp,loc))+"\n")
        os.sync()
        tasks=[]
        def add(layout,split,mode,cores=1,conc=1,width=6,kind="error",contract="presence",warm=False,run=0,cases=None):
            cases=cases or {"train":["i0","i1"],"val":["i2","i3"],"test":["i4","i5"]}[split]
            tasks.append((root/layout,dict(mode=mode,contract=contract,cases=cases,concurrency=conc,width=width,kind=kind,
                                         split=split,repeat=run),cores,warm))
        methods=["unique","seq","par","fused","routed","early","summary","hybrid"]
        for layout in [p.name for p in layouts]:
            for split in ("train","val","test"):
                for mode in methods:add(layout,split,mode)
            for mode in ("seq","par","fused","routed","summary"):
                add(layout,"test",mode,contract="count")
        for layout in ("small-mixed","high-mixed","near-case"):
            for mode in ("unique","par","fused","routed","summary","hybrid"):
                for cores,conc,width,kind,warm in [(2,1,6,"error",False),(2,2,6,"error",False),
                    (1,1,2,"error",False),(1,1,6,"timeout",False),(1,1,6,"error",True)]:
                    add(layout,"test",mode,cores,conc,width,kind,warm=warm)
                add(layout,"test",mode,run=1)
        random.Random(710).shuffle(tasks)
        assert len(tasks)==311
        assert all(s["contract"] in ("count","presence") for _,s,_,_ in tasks)
        with (out/"trials.jsonl").open("x") as f:
            for loc,spec,cores,warm in tasks:
                r=run(grp,clp,loc,spec,cores,warm)
                if r["result"]:
                    oracle=json.loads((root.parent/(loc.name+".oracle")).read_text())
                    def right(job):
                        vals=[oracle[job["cid"]].get(m,0) for m in marks(spec["width"],spec["kind"])]
                        return job["vector"]==([int(v>0) for v in vals] if spec["contract"]=="presence" else vals)
                    r["correct"]=all(right(job) for job in r["result"]["jobs"])
                f.write(json.dumps(r,separators=(",",":"))+"\n");f.flush()
    finally:grp.rmdir()
if __name__=="__main__":main(*map(Path,sys.argv[1:]))
