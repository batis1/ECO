"""Policies operate only on a blinded case key, feature list and scope metadata."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,os,subprocess,time
from pathlib import Path

SERVICES=("adservice","cartservice","checkoutservice","emailservice","frontend","paymentservice")
def marks(width,kind):
    return [s+"_"+kind for s in SERVICES[:width]]
def measured(cmd):
    t=time.perf_counter_ns()
    r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
    if r.returncode:raise RuntimeError(str(r.returncode)+":"+r.stderr.decode(errors="replace")[-250:])
    return r.stdout,(time.perf_counter_ns()-t)/1e6
def investigate(clp,loc,cid,features,mode,contract="presence"):
    t=time.perf_counter_ns()
    catalog=json.loads((loc/"catalog.json").read_bytes())
    ids=[a["id"] for a in catalog if cid in a["owners"] and
         any(m.rsplit("_",1)[0] in a["owners"][cid] for m in features)]
    if mode in ("mark_index", "one_or_scan"):
        ids=[a["id"] for a in catalog if any(m in a["labels"].get(cid,()) for m in features)]
    meta_ms=(time.perf_counter_ns()-t)/1e6
    base=[clp,"s",loc/"archives"]
    calls=[]
    def get(cmd):
        data,ms=measured(cmd)
        calls.append(ms)
        return data
    mode0=mode
    if mode=="one_or_scan":
        mode="mark_index" if len(ids)==1 else "fused"
    if mode=="hybrid":
        mode="routed" if len(ids)==1 else ("unique" if contract=="presence" else "fused")
    ors="("+" OR ".join("mark: "+m for m in features)+")"
    def scan(strategy,shard=None):
        args=["--archive-id",shard] if shard else []
        options=["--unique","mark"] if strategy=="unique" else ["--projection","mark"]
        raw=get([*base,"cid: "+cid+" AND "+ors,*args,*options])
        key="value" if strategy=="unique" else "mark"
        return Counter(json.loads(l)[key] for l in raw.splitlines())
    def push(m):
        raw=get([*base,"cid: "+cid+" AND mark: "+m,"--count"])
        return m,sum(json.loads(l)["count"] for l in raw.splitlines())
    if mode=="summary":
        counts=json.loads((loc/"summary.json").read_bytes())[cid]
    elif mode in ("seq","par"):
        if mode=="seq":counts=dict(map(push,features))
        else:
            with ThreadPoolExecutor(max_workers=2) as ex:counts=dict(ex.map(push,features))
    elif mode in ("routed","early"):
        counts=Counter()
        for shard in ids:
            counts.update(scan("unique" if contract=="presence" else "fused",shard))
            if mode=="early" and contract=="presence" and all(counts[m] for m in features):break
    elif mode in ("fused", "guarded", "exists", "service_index", "mark_index"):
        # Reuse the Rust streaming reducer from the previous milestone.
        q="cid: "+cid+" AND "+ors
        if mode=="exists":
            q+=" AND container_name: *"
        if mode=="guarded":
            # Valid only for import_blind records with a checked mark -> service invariant.
            services=sorted({m.rsplit("_",1)[0] for m in features})
            if not services or not set(services).issubset(SERVICES):
                raise ValueError("unsupported service guard")
            q+=" AND ("+" OR ".join("container_name: "+s for s in services)+")"
        counts=Counter()
        for shard in (ids if mode in ("service_index", "mark_index") else [None]):
            scope=["--archive-id",shard] if shard else []
            raw=get([os.environ["TRIAGE_REDUCER"],json.dumps([{"mark":m} for m in features]),
                     *base,q,"--projection","mark",*scope])
            counts.update(dict(zip(features,json.loads(raw)["counts"],strict=True)))
    else:
        if contract!="presence":raise ValueError("distinct cannot return counts")
        counts=scan("unique")
    vector=[counts.get(m,0) for m in features]
    if contract=="presence":vector=[int(n>0) for n in vector]
    return dict(vector=vector,calls_ms=calls,metadata_ms=meta_ms,elapsed_ms=(time.perf_counter_ns()-t)/1e6,
                candidates=len(ids),narch=len(catalog),strategy=mode0,actual=mode)

def prepare(clp,loc):
    """Full build and exactly-once per-shard additions. Measure catalog separately at ingest."""
    start=time.perf_counter_ns()
    b,_=measured([clp,"s",loc/"archives","NOT cid: ambient","--projection","cid","mark"])
    def fold(b):
        r={}
        for line in b.splitlines():
            x=json.loads(line)
            r.setdefault(x["cid"],Counter())[x["mark"]]+=1
        return r
    expected=fold(b)
    full_ms=(time.perf_counter_ns()-start)/1e6
    acc={}
    seen=set()
    costs=[]
    for entry in json.loads((loc/"catalog.json").read_bytes()):
        t=time.perf_counter_ns()
        def update():
            if entry["hash"] in seen:return False
            data,_=measured([clp,"s",loc/"archives","NOT cid: ambient","--archive-id",entry["id"],"--projection","cid","mark"])
            for c,h in fold(data).items():acc.setdefault(c,Counter()).update(h)
            seen.add(entry["hash"])
            stage=loc/"summary.tmp"
            stage.write_text(json.dumps(acc))
            os.replace(stage,loc/"summary.json")
            return True
        assert update() and not update()
        costs.append((time.perf_counter_ns()-t)/1e6)
    assert acc==expected
    return dict(layout=loc.name,full_compute_ms=full_ms,incremental_ms=costs,summary_bytes=(loc/"summary.json").stat().st_size)
