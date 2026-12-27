"""Trusted importer; scoring labels are written outside the query-visible tree."""
import hashlib, json, re, sys
from pathlib import Path
import pyarrow.parquet as pq

CASES=["re3ob_adservice_f3_1","re3ob_cartservice_f1_1","re3ob_emailservice_f2_2",
       "re3ob_adservice_f4_2","re3ob_emailservice_f3_3","re3ob_cartservice_f1_3"]
def main(src,out):
    out.mkdir()
    labels={}
    hashes={}
    for i,name in enumerate(CASES):
        cid=f"i{i}"
        p=src/(name+".parquet")
        hashes[name]=hashlib.sha256(p.read_bytes()).hexdigest()
        labels[cid]=name.split("_")[1]
        with (out/(cid+".jsonl")).open("x",encoding="utf8",newline="\n") as f:
            for batch in pq.ParquetFile(p).iter_batches(batch_size=8192):
                for row in batch.to_pylist():
                    msg=(row["message"] or "").lower()
                    kind="timeout" if re.search(r"timeout|timed out|deadline",msg) else "error" if re.search(r"error|except|fail|unavailable",msg) else "ok"
                    row.update(cid=cid,mark=(row["container_name"] or "unknown")+"_"+kind)
                    f.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
    (out.parent/"resource-evaluator.json").write_text(json.dumps(dict(labels=labels,source_hashes=hashes)))
if __name__=="__main__": main(*map(Path,sys.argv[1:]))
