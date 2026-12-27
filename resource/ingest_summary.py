"""Fixed feature family materialized from the six incident streams at intake."""
import hashlib,json,os,sys,time,subprocess
from pathlib import Path
from collections import Counter
from campaign import release,kv,devices

def update(p,store):
    t=time.perf_counter_ns()
    with p.open("rb") as f:key=hashlib.file_digest(f,"sha256").hexdigest()
    state=json.loads(store.read_text()) if store.exists() else {"seen":[],"counts":{}}
    if key in state["seen"]:return False
    with p.open("rb") as f:
        counts=Counter()
        for line in f:
            r=json.loads(line)
            assert r["cid"]==p.stem
            counts[r["mark"]]+=1
    assert p.stem not in state["counts"]
    state["counts"][p.stem]=counts
    state["seen"].append(key)
    tmp=store.with_suffix(".stage")
    with tmp.open("w") as f:
        json.dump(state,f);f.flush();os.fsync(f.fileno())
    os.replace(tmp,store)
    fd=os.open(store.parent,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    return (time.perf_counter_ns()-t)/1e6

def main(src,dst):
    cg=Path("/sys/fs/cgroup")/("triage-ingest-"+str(os.getpid()))
    cg.mkdir()
    try:
        (cg/"cpu.max").write_text("100000 100000")
        (cg/"memory.max").write_text(str(96<<20))
        (cg/"memory.swap.max").write_text("0")
        def join():
            (cg/"cgroup.procs").write_text(str(os.getpid()))
            os.sched_setaffinity(0,[min(os.sched_getaffinity(0))])
        for p in src.glob("*.jsonl"):
            with p.open("rb") as h:os.posix_fadvise(h.fileno(),0,0,os.POSIX_FADV_DONTNEED)
        t=time.perf_counter_ns()
        r=subprocess.run([sys.executable,__file__,"child",src,dst/"ingest-state.json"],capture_output=True,preexec_fn=join,check=True)
        record=dict(wall_ms=(time.perf_counter_ns()-t)/1e6,steps=json.loads(r.stdout),cpu_ms=kv(cg/"cpu.stat")["usage_usec"]/1000,peak_bytes=int((cg/"memory.peak").read_text()),devices=devices(cg/"io.stat"))
        (dst/"intake.json").write_text(json.dumps(record))
    finally:release(cg)
if __name__=="__main__":
    if sys.argv[1]=="child":
        store=Path(sys.argv[3])
        assert not store.exists()
        rows=[]
        for p in sorted(Path(sys.argv[2]).glob("*.jsonl")):
            ms=update(p,store)
            t=time.perf_counter_ns()
            assert update(p,store) is False
            rows.append(dict(source=p.stem,bytes=p.stat().st_size,update_ms=ms,replay_ms=(time.perf_counter_ns()-t)/1e6))
        print(json.dumps(rows))
    else:main(*map(Path,sys.argv[1:]))
