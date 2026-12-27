"""Cold confirmation of the two successful reshard plans plus CLI startup probes."""
from pathlib import Path
import json,os,sys,subprocess,time
from campaign import kv,release,run,marks
def main(clp,loc,oracle,out):
    truth=json.loads(oracle.read_text())
    grp=Path("/sys/fs/cgroup")/("triage-confirm-"+str(os.getpid()))
    grp.mkdir()
    try:
        (grp/"cgroup.subtree_control").write_text("+cpu +memory +io")
        os.sync()
        with (out/"confirm.jsonl").open("x") as f:
            for rep,mode in enumerate(("fused","unique","unique","fused")):
                s=dict(cases=["i4","i5"],split="test",mode=mode,contract="presence",kind="error",width=6,concurrency=1,repeat=rep+1)
                r=run(grp,clp,loc,s,1,False)
                if r["result"]:r["correct"]=all(j["vector"]==[int(truth[j["cid"]].get(m,0)>0) for m in marks(6,"error")] for j in r["result"]["jobs"])
                print(json.dumps(r),file=f,flush=True)
        with (out/"startup.jsonl").open("x") as f:
            for i in range(8):
                cg=grp/"startup"
                cg.mkdir()
                try:
                    (cg/"memory.max").write_text(str(96<<20))
                    (cg/"memory.swap.max").write_text("0")
                    (cg/"cpu.max").write_text("100000 100000")
                    def join():
                        (cg/"cgroup.procs").write_text(str(os.getpid()))
                        os.sched_setaffinity(0,[min(os.sched_getaffinity(0))])
                        os.setgroups([]);os.setgid(65534);os.setuid(65534)
                    t=time.perf_counter_ns()
                    cmd=[clp,"--help"] if i%2==0 else [sys.executable,"-c","pass"]
                    subprocess.run(cmd,preexec_fn=join,stdout=subprocess.DEVNULL,check=True)
                    print(json.dumps(dict(kind="clp_help" if i%2==0 else "python_empty",wall_ms=(time.perf_counter_ns()-t)/1e6,
                        cpu_ms=kv(cg/"cpu.stat")["usage_usec"]/1000,peak_bytes=int((cg/"memory.peak").read_text()))),file=f,flush=True)
                finally:release(cg)
    finally:grp.rmdir()
if __name__=="__main__":main(*map(Path,sys.argv[1:]))
