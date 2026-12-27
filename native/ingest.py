"""Stream full Loghub tables into sealed CLP-S archives and a separate raw oracle."""
import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

BLOCK = 131072


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build(root, clp, name):
    src = root / (name+".zip")
    dest = root/name
    dest.mkdir()
    csv.field_size_limit(16 << 20)
    info = dict(name=name, block=BLOCK, source_sha256=sha(src), engine_sha256=sha(clp), archives=[])
    with zipfile.ZipFile(src) as z, z.open(f"{name}/{name}_full.log_structured.csv") as h, \
        tempfile.TemporaryDirectory(dir=root) as tmp, (root/(name+".oracle")).open("xb") as ref:
        data = iter(csv.reader(io.TextIOWrapper(h, encoding="utf8", newline="")))
        if next(data)!=["LineId","Content","EventId","EventTemplate"]:
            raise ValueError("changed columns")
        n = 0
        path = Path(tmp)/"batch.jsonl"
        while True:
            lo = n+1
            with path.open("wb") as f:
                for _ in range(BLOCK):
                    row = next(data,None)
                    if row is None:
                        break
                    _, text, code, _ = row
                    k = int(code[1:])
                    if code!=f"E{k}":
                        raise ValueError(code)
                    n += 1
                    length = len(text.encode())
                    ref.write(struct.pack("<II",k,length))
                    f.write((f'{{"seq":{n},"event":"{code}","size":{length},"message":'+
                             json.dumps(text,ensure_ascii=False)+"}\n").encode())
            if n < lo:
                break
            loc = Path(tmp)/str(lo)
            subprocess.run([clp,"c","--single-file-archive",loc,path],check=True,stdout=subprocess.DEVNULL)
            p, = loc.iterdir()
            item = dict(path=p.name,lo=lo,hi=n,bytes=p.stat().st_size,sha256=sha(p))
            p.rename(dest/p.name)
            info["archives"].append(item)
            if len(info["archives"])%16==0:
                print(name,n,flush=True)
    info.update(rows=n, oracle_sha256=sha(root/(name+".oracle")))
    (root/(name+".json")).write_text(json.dumps(info,indent=2))
    print(name,n,len(info["archives"]),flush=True)


if __name__=="__main__":
    for dataset in sys.argv[3:]:
        build(Path(sys.argv[1]),Path(sys.argv[2]),dataset)
