"""Separate instrumented pass. Sum of live RSS is sampled, not cgroup memory.peak."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from bench import F,execute,enc

def tree_rss(pid):
    queue=[pid]
    seen=set()
    total=0
    while queue:
        n=queue.pop()
        if n in seen: continue
        seen.add(n)
        p=Path("/proc")/str(n)
        try:
            total+=int((p/"statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")
            for t in (p/"task").iterdir():
                queue.extend(map(int,(t/"children").read_text().split()))
        except (FileNotFoundError,ProcessLookupError): pass
    return total

def main(clp,red,root):
    with TemporaryDirectory() as tmp:
        summary=Path(tmp)/"summary"
        for mode in ("build_summary","sequential","parallel","stream_fused","stream_broad","summary"):
            child=subprocess.Popen([sys.executable,__file__,"child",clp,red,root,summary,mode],stdout=subprocess.PIPE)
            high=samples=0
            while child.poll() is None:
                samples+=1
                high=max(high,tree_rss(child.pid))
                sleep(.001)
            raw=child.stdout.read()
            if child.returncode: raise RuntimeError(mode)
            print(enc(dict(mode=mode,sampled_peak_tree_rss_bytes=high,samples=samples,counts=json.loads(raw))))
if __name__=="__main__":
    if sys.argv[1]=="child":
        clp,red,root,summary=map(Path,sys.argv[2:6])
        m=json.loads((root/"manifest.json").read_text())
        print(enc(execute(clp,red,root/"archives",m,F,1705353846,1705355287,sys.argv[6],summary,0)["counts"]))
    else:
        main(*map(Path,sys.argv[1:]))
