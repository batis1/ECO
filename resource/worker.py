"""Query-only subprocess. No labels, source filenames or oracle passed in."""
import ctypes,json,os,sys,time
import resource
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from policies import investigate,marks

def sandbox(allowed):
    # Restrict read, execute and directory traversal. No external agents or user scripts.
    libc=ctypes.CDLL(None,use_errno=True)
    mask=ctypes.c_uint64(1|4|8)
    rules=libc.syscall(444,ctypes.byref(mask),8,0)
    class Rule(ctypes.Structure):
        _pack_=1
        _fields_=[("allowed",ctypes.c_uint64),("fd",ctypes.c_int32)]
    for path in allowed:
        p=Path(path)
        if not p.exists():continue
        fd=os.open(p,os.O_PATH)
        attr=Rule(13 if p.is_dir() else 5,fd)
        if libc.syscall(445,rules,1,ctypes.byref(attr),0):raise OSError(ctypes.get_errno(),str(p))
        os.close(fd)
    if libc.prctl(38,1,0,0,0) or libc.syscall(446,rules,0):raise OSError(ctypes.get_errno(),"Landlock")
    os.close(rules)

def main(a):
    clp,loc=Path(a["clp"]),Path(a["loc"])
    sandbox([loc,clp.parents[1],os.environ["TRIAGE_REDUCER"],"/usr","/lib","/lib64","/etc/ld.so.cache","/proc/self/io","/dev/null"])
    try: open("/etc/passwd")
    except PermissionError: pass
    else: raise RuntimeError("blind isolation failed")
    features=marks(a["width"],a["kind"])
    def readbytes():
        return int(dict(s.split(":") for s in Path("/proc/self/io").read_text().splitlines())["read_bytes"])
    start=time.perf_counter_ns()
    before=readbytes()
    def job(cid):
        entered=time.perf_counter_ns()
        r=investigate(clp,loc,cid,features,a["mode"],a["contract"])
        r.update(cid=cid,wait_ms=(entered-start)/1e6,response_ms=(time.perf_counter_ns()-start)/1e6)
        return r
    with ThreadPoolExecutor(max_workers=a["concurrency"]) as ex:results=list(ex.map(job,a["cases"]))
    print(json.dumps(dict(jobs=results,worker_ms=(time.perf_counter_ns()-start)/1e6,proc_read_bytes=readbytes()-before,
                          max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)))
if __name__=="__main__":main(json.loads(sys.argv[1]))
