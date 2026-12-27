"""Extract selected Ubuntu Noble build dependencies into a private workspace only."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys

DEFAULT = """g++-13-x86-64-linux-gnu libstdc++-13-dev ninja-build libfmt-dev libfmt9 libspdlog-dev libspdlog1.12
nlohmann-json3-dev libmsgpack-cxx-dev libabsl-dev libabsl20220623t64 libsimdjson-dev libsimdjson19 libboost1.83-dev
libzstd-dev libarchive-dev libhowardhinnant-date-dev libxxhash-dev libboost-program-options1.83-dev libboost-filesystem1.83-dev""".split()


def install(root, names):
    root.mkdir(exist_ok=True)
    desc = sp.check_output(["apt-cache","show",*names], text=True)
    packages = [dict(line.split(": ",1) for line in block.splitlines() if ": " in line)
                for block in desc.strip().split("\n\n")]
    for name in names:
        path = root/(name+".deb")
        for item in packages:
            if item.get("Package") != name or "Filename" not in item:
                continue
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=item["SHA256"]:
                url = "https://archive.ubuntu.com/ubuntu/"+item["Filename"]
                if sp.call(["curl","-fsSL","--max-time","120",url,"-o",path]):
                    continue
            if hashlib.sha256(path.read_bytes()).hexdigest()!=item["SHA256"]:
                continue
            sp.run(["dpkg-deb","-x",path,root],check=True)
            print(name,item["Version"],flush=True)
            break
        else:
            print("unavailable",name,flush=True)


if __name__=="__main__":
    install(Path(sys.argv[1]),sys.argv[2:] or DEFAULT)
