"""Differential integration and fail-closed checks with real compressed archives."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from bench import build,validate,execute,oracle,enc,process,now
from workload import generate

def verify(clp,red,root):
    root=Path(root)
    passed=[]
    edge=[dict(timestamp=t,message=m) for t,m in [(0,"x"),(1,"x"),(1,"x"),(2,None),(3,"x")]]
    edge.append({"timestamp":2})
    fs=[{"message":"x"},{"container_name":"nobody"}]
    arc,m=build(clp,root/"edge",edge,"mixed")
    validate(arc,m)
    for lo,hi in [(1,3),(2,3),(0,0),(-5,10)]:
        expected=oracle(edge,fs,lo,hi)
        for mode in ("sequential","parallel","broad","fused","stream_broad","stream_fused","build_summary","summary"):
            assert execute(clp,red,arc,m,fs,lo,hi,mode,root/"summary",0)["counts"]==expected
        passed.append(f"two archives, duplicates/null/missing, [{lo},{hi}): {expected}")
    def must_fail(label,fn):
        try: fn()
        except (ValueError,RuntimeError,subprocess.TimeoutExpired): passed.append(label)
        else: raise AssertionError(label)
    must_fail("invalid KQL fails",lambda:process([clp,"s",arc,"("]))
    must_fail("stale summary key rejected",lambda:execute(clp,red,arc,m,fs,10,11,"summary",root/"summary",0))
    must_fail("valid prefix followed by producer failure discarded",lambda:process(
        [red,enc(fs),"/bin/sh","-c","echo '{}'; exit 3"]))
    must_fail("truncated projected JSON rejected",lambda:process([red,enc(fs)],b'{"message":'))
    next(p for p in arc.rglob("*") if p.is_file()).unlink()
    must_fail("missing archive file rejected before query",lambda:validate(arc,m))
    public,private=root/"public",root/"evaluator"
    generate(public,private)
    decisions=[]
    for case in sorted(public.glob("*.jsonl")):
        rows=[json.loads(line) for line in case.read_text().splitlines()]
        a,manifest=build(clp,root/("archive-"+case.stem),rows,"mixed")
        counts={}
        trajectory=[]
        for key,msg,lo,hi in [("timeout","timeout",0,7),("early_dequeue","dequeue",0,3),("late_dequeue","dequeue",3,7)]:
            rec=execute(clp,red,a,manifest,[{"message":msg}],lo,hi,"individual",root/"unused",0)
            counts[key]=rec["counts"][0]
            trajectory.append(dict(type="tool_call",tool="clp_count",args=dict(message=msg,start=lo,end=hi),
                                   count=counts[key],ms=rec["wall_ns"]/1e6))
        task=dict(case_id=case.stem,counts=counts)
        r=subprocess.run([sys.executable,"-I","-S",Path(__file__).with_name("blind.py")],
            input=enc(task).encode(),capture_output=True,check=True,cwd="/",env={},close_fds=True,timeout=8)
        prediction=json.loads(r.stdout)
        truth=json.loads((private/(case.stem+".json")).read_text())
        checkpoint=next(x["state"] for x in truth["state_journal"] if x["tick"]==1 and x["role"]=="worker")
        assert ("job" in checkpoint["queued"])==truth["saturated"]
        assert bool(checkpoint["waiting_ack"])==truth["delayed"]
        expected="abstain" if truth["gap"] else "worker" if truth["saturated"] else "acknowledgment" if truth["delayed"] else "healthy"
        assert prediction["reasoning"]==expected
        decisions.append(dict(task=task,prediction=prediction,trajectory=trajectory,
                              observations=rows,truth=truth))
    gaps=[x for x in decisions if x["truth"]["gap"]]
    assert gaps[0]["observations"]==gaps[1]["observations"] and gaps[0]["truth"]["saturated"]!=gaps[1]["truth"]["saturated"]
    passed.extend(["blinded decisions on 5 isolated executions","identical observable rows under two distinct hidden faults"])
    return dict(checks=passed,controlled=decisions)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(verify(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),tmp),indent=2))
