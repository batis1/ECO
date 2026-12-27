"""Build independent physical layouts from the same blind records and background prefix."""
import gzip, hashlib, itertools, json, os, subprocess, sys, time, zlib
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

def j(x): return json.dumps(x,separators=(",",":"),sort_keys=True)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def background(src):
    with gzip.open(src/"gh14.gz","rt") as a,gzip.open(src/"gh15.gz","rt") as b:
        for pair in itertools.zip_longest(a,b):
            for raw in pair:
                if raw:
                    # Keep original event text as log payload. Never publish or classify background.
                    yield j({"cid":"ambient","message":raw.rstrip(),"mark":"ambient_ok"}).encode()+b"\n"

def main(clp,inputs,blind,root):
    root.mkdir()
    # Four interleaved buckets of independent public events. Cutoffs are
    # calibrated from a real CLP pilot; no incident labels inform selection.
    bgs=[root/f"background-{i}.jsonl" for i in range(4)]
    limits=[[] for _ in bgs]
    source=background(inputs)
    def extend(handles,target):
        while handles[0].tell()<target:
            for h in handles: h.write(next(source))
        for h in handles: h.flush()
        return [h.tell() for h in handles]
    with TemporaryDirectory(dir=root) as tmp:
        probe=Path(tmp)
        with bgs[0].open("wb") as a,bgs[1].open("wb") as b,bgs[2].open("wb") as c,bgs[3].open("wb") as d:
            hs=[a,b,c,d]
            low=extend(hs,10<<20)
            subprocess.run([clp,"c",probe/"probe",bgs[0]],check=True,stdout=subprocess.DEVNULL)
            z=sum(p.stat().st_size for p in (probe/"probe").rglob("*") if p.is_file())
            target=int(low[0]*(24<<20)/z)
            near=extend(hs,target)
            high=extend(hs,int(target*1.40))
    cases=sorted(blind.glob("*.jsonl"))
    for name,cut,layout,n in [("small-mixed",low,"mix",4),("near-mixed",near,"mix",4),
        ("high-mixed",high,"mix",4),("near-case",near,"case",4),("near-service",near,"service",4),
        ("near-eight",near,"mix",8),("high-case",high,"case",4)]:
        loc=root/name
        loc.mkdir()
        archives=loc/"archives"
        archives.mkdir()
        prep=time.monotonic()
        meta=[]
        with TemporaryDirectory(dir=root) as tmp:
            paths=[Path(tmp)/str(i) for i in range(n)]
            hs=[p.open("wb") for p in paths]
            for i,p in enumerate(bgs):
                with p.open("rb") as f:
                    while f.tell()<cut[i]:
                        line=f.readline()
                        hs[(i+(4 if n==8 and (zlib.crc32(line)&1) else 0))%n].write(line)
            owners=[defaultdict(set) for _ in paths]
            counts=defaultdict(Counter)
            for i,p in enumerate(cases):
                with p.open("rb") as f:
                    for k,line in enumerate(f):
                        r=json.loads(line)
                        shard=(k if layout=="mix" else i if layout=="case" else zlib.crc32(r["container_name"].encode()))%n
                        hs[shard].write(line)
                        owners[shard][r["cid"]].add(r["container_name"])
                        counts[r["cid"]][r["mark"]]+=1
            for h in hs:h.close()
            for idx,p in enumerate(paths):
                old=set(archives.iterdir())
                subprocess.run([clp,"c","--single-file-archive",archives,p],stdout=subprocess.DEVNULL,check=True)
                new,=set(archives.iterdir())-old
                meta.append(dict(id=new.name,size=new.stat().st_size,hash=digest(new),
                                 owners={k:sorted(v) for k,v in owners[idx].items()}))
        (loc/"catalog.json").write_text(j(meta))
        # Raw oracle is evaluator-only. Never pass it to a query worker.
        (root.parent/(name+".oracle")).write_text(j(counts))
        print(j(dict(layout=name,archives=meta,prepare_s=time.monotonic()-prep,
                     background_prefix_bytes=cut,blind_hashes=[digest(p) for p in cases])),flush=True)
if __name__=="__main__": main(*map(Path,sys.argv[1:]))
