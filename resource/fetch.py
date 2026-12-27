"""Fetch the original inputs and reject byte changes before experimental use."""
from pathlib import Path
import hashlib,json,shutil,sys
from urllib.request import urlopen

REV="8b6c06a7a15bcecdbf70b611a13b789c5925dc17"
def main(out):
    out.mkdir(exist_ok=True)
    sources=json.loads((Path(__file__).resolve().parents[1]/"results/resource/evaluator.json").read_text())["source_hashes"]
    items=[(name+".parquet",f"https://huggingface.co/datasets/phamquiluan/RCAEval/resolve/{REV}/{name}/logs.parquet",h) for name,h in sources.items()]
    items.extend([("gh14.gz","https://data.gharchive.org/2024-01-10-14.json.gz","5cb492f287325e48149085fa8c3b8a66926f4f66232deb42bd3190deaad0b199"),
        ("gh15.gz","https://data.gharchive.org/2023-08-15-15.json.gz","62c887aac6eabc6fd99ad152c29e2add2fcd4fac06fa41d48c89ae2cc8bbb311")])
    for name,url,h in items:
        p=out/name
        if not p.exists():
            tmp=p.with_suffix(".part")
            with urlopen(url,timeout=120) as src,tmp.open("wb") as dst:shutil.copyfileobj(src,dst)
            with tmp.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==h
            tmp.rename(p)
        with p.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==h
if __name__=="__main__":main(Path(sys.argv[1]))
