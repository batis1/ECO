"""Fetch the published Loghub-2.0 archives. No logs are included in this repository."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import zipfile

SOURCES = {
    "Hadoop": "e8d413f0ea3f3e90956f185da9d635a8",
    "OpenStack": "707faeedf8b1b9f920c073114139a023",
    "HPC": "07d035b50ede61f7850e0453e43f85bb",
    "Zookeeper": "e696a94a9b703eb3fd93a2c78e3050ed",
    "HealthApp": "6b90126e1c78591454aef10ecc1da098",
    "Mac": "e5b392e013be0f10a55b5b009f4b9c9d",
    "OpenSSH": "fef920579c366462ea7d341af8f533d8",
}


def fetch(root, name):
    path = root / (name + ".zip")
    url = "https://zenodo.org/records/8275861/files/" + name + ".zip?download=1"
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "90", "-o", tmp, url], check=True)
        if hashlib.md5(tmp.read_bytes(), usedforsecurity=False).hexdigest() != SOURCES[name]:
            raise ValueError("download checksum mismatch " + name)
        tmp.rename(path)
    if hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest() != SOURCES[name]:
        raise ValueError("checksum mismatch " + name)
    return path


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    args = p.parse_args()
    args.root.mkdir(exist_ok=True)
    for key in SOURCES:
        with zipfile.ZipFile(fetch(args.root, key)) as z:
            print(key, [(f.filename, f.file_size) for f in z.infolist()][:6], flush=True)
