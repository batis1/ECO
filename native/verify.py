"""Cross-check the persistent native reader, raw row oracle and unmodified clp-s."""
from pathlib import Path
import argparse
import json
import random
import subprocess
import time
from experiment import read_inputs,oracle


def verify(root, driver, cli, name):
    meta,data=read_inputs(root,name)
    n=len(data)
    cases=[]
    for i in [1,255,256,257,8191,8192,8193,131071,131072,131073,n//2,n]:
        event,size=map(int,data[i-1])
        for threshold in [size,size+1]:
            cases.append(dict(event=event,lo=i,hi=i,size=threshold))
    cases.extend([dict(event=99999999,lo=1,hi=n,size=0),dict(event=1,lo=n+1,hi=n+2,size=0)])
    rng=random.Random(123)
    for j in range(120):
        width=rng.choice([1,255,256,8191,8192,8193,131071,131072,140000,n//2])
        lo=rng.randrange(n-width+1)
        key,size=map(int,data[lo+width//2])
        cases.append(dict(event=key,lo=lo+1,hi=lo+width,size=rng.choice([0,1,size,size+1,64])))
    cases.append(dict(event=int(data[0][0]),size=int(data[0][1]),lo=1,hi=n))
    expected=[oracle(data,q) for q in cases]
    commands=[dict(q,plan=p) for q in cases for p in ("packed","blocked","local","tile_scan","tile_block")]
    malformed=[dict(event=-1,lo=1,hi=2,size=0),dict(event=1,lo=2,hi=1,size=0),{},dict(cases[0],plan="bogus")]
    buf="".join(json.dumps(q)+"\n" for q in commands+malformed+[cases[0]])
    r=subprocess.run([driver,root/(name+".json")],input=buf,text=True,capture_output=True,check=True)
    answers=list(map(json.loads,r.stdout.splitlines()))
    if len(answers)!=len(commands)+5 or not all("error" in a for a in answers[-5:-1]) or answers[-1]["count"]!=expected[0]:
        raise ValueError("bad request handling")
    for i,a in enumerate(answers[:len(commands)]):
        if a["count"]!=expected[i//5]:
            raise ValueError((i,a,commands[i],expected[i//5]))
    checks=[]
    for i in [18,24,len(cases)-1]:
        q=cases[i]
        expr="event: E{event} AND seq >= {lo} AND seq <= {hi} AND size >= {size}".format(**q)
        t=time.monotonic()
        p=subprocess.run([cli,"s",root/name,expr,"--count"],capture_output=True,text=True,check=True,timeout=180)
        count=sum(json.loads(x)["count"] for x in p.stdout.splitlines())
        if count!=expected[i]:
            raise ValueError((i,count,expected[i]))
        checks.append(dict(query=q,count=count,seconds=time.monotonic()-t))
    print(json.dumps(dict(name=name,matched=len(commands),rejected=4,recovery=1,stock=checks)),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("root","driver","cli"):
        p.add_argument(key,type=Path)
    p.add_argument("datasets", nargs="+")
    a=p.parse_args()
    for d in a.datasets:
        verify(a.root,a.driver,a.cli,d)
