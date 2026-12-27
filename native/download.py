"""Fetch the two larger held-out archives from Loghub-2.0."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

DATA = {"BGL":"521ee643375bb6e9d0dd88636ff7ece1","Spark":"ca0ef9c6e8ece0df602793bd302e03a6",
        "Thunderbird":"a8d365d003845c3bef61661375513910"}


def main(root):
    root.mkdir(exist_ok=True)
    for name, md5 in DATA.items():
        path = root/(name+".zip")
        tmp = path.with_suffix(".part")
        if not path.exists():
            subprocess.run(["curl","-fsSL","--retry","3","--max-time","1100",
                            "-o",tmp,"https://zenodo.org/records/8275861/files/"+path.name+"?download=1"],check=True)
        with (path if path.exists() else tmp).open("rb") as f:
            if hashlib.file_digest(f,"md5").hexdigest()!=md5:
                raise ValueError(name)
        if not path.exists():
            tmp.rename(path)
        with zipfile.ZipFile(path) as z:
            print(name, [(e.filename, e.file_size) for e in z.infolist()][:6],flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]))
