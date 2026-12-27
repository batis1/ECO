"""Trusted ingestion only. Write original Parquet records to JSON lines in original order."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
import pyarrow.parquet as pq

REV = "8b6c06a7a15bcecdbf70b611a13b789c5925dc17"
SOURCE = f"https://huggingface.co/datasets/phamquiluan/RCAEval/resolve/{REV}/re2ob_checkoutservice_cpu_1/logs.parquet"
EXPECTED = "e1a25e50c8b0beae4b2886df54d86d2f28877d0b611fed98411e9c0b0c77dad3"

def convert(path, dest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("unexpected source bytes")
    f = pq.ParquetFile(path)
    if f.schema_arrow.names != ["timestamp","container_name","message"]:
        raise ValueError("unsupported schema")
    with dest.open("x", encoding="utf-8", newline="\n") as out:
        for batch in f.iter_batches():
            for row in batch.to_pylist():
                out.write(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",",":"))+"\n")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    if not args.source.exists():
        with urlopen(SOURCE,timeout=60) as response:
            args.source.write_bytes(response.read())
    convert(args.source,args.output)
