"""Four local processes, real IPC, virtual ticks. No wall-clock latency claims."""
import json
import multiprocessing as mp
from collections import deque
from pathlib import Path

def component(role, pipe, saturated, delayed):
    pending, done = deque(), set()
    if role=="worker" and saturated:
        pending.extend([None]*4)
    while True:
        t, data = pipe.recv()
        if t < 0:
            return
        if role == "gateway":
            done.update(data)
            val = ["job"] if t == 0 else []
            events = ["timeout"] if t == 2 and "job" not in done else []
        elif role == "dispatcher":
            val, events = data, ["dispatch"] * len(data)
        elif role == "queue":
            pending.extend(data)
            val = [pending.popleft()] if pending else []
            events = ["ready"] * len(val)
        else:
            pending.extend(data)
            val, events = [], []
            if pending:
                job = pending.popleft()
                if job is None:
                    events.append("background_work")
                else:
                    done.add((t + (4 if delayed else 0),job))
                    events.append("dequeue")
            for target, job in sorted(done.copy()):
                if t >= target:
                    val.append(job)
                    events.append("ack")
                    done.remove((target,job))
        # State tap for the evaluator. It does not depend on the log exporter.
        state = {"queued":list(pending), "outbound":list(val),
                 "waiting_ack":sorted(done) if role=="worker" else []}
        pipe.send((val, events, state))

def generate(public, private):
    public.mkdir(parents=True,exist_ok=True)
    private.mkdir(mode=0o700,parents=True,exist_ok=True)
    cases=[(False,False,False),(True,False,False),(False,True,False),
           (True,False,True),(False,True,True)]
    # Opaque IDs; the separate evaluator owns the intervention map.
    for cid,(sat,delay,gap) in zip(["c71","c09","c84","c52","c36"],cases):
        actors=[]
        try:
            for role in ("gateway","dispatcher","queue","worker"):
                parent,child=mp.Pipe()
                proc=mp.Process(target=component,args=(role,child,sat,delay))
                proc.start()
                child.close()
                actors.append((role,parent,proc))
            observed,truth,state_journal=[],[],[]
            value=[]
            for tick in range(7):
                for role,pipe,_ in actors:
                    pipe.send((tick,value))
                    value,events,state=pipe.recv()
                    state_journal.append({"tick":tick,"role":role,"state":state})
                    for event in events:
                        row=dict(timestamp=tick,container_name=role,message=event)
                        truth.append(row)
                        if not (gap and role=="worker"):
                            observed.append(row)
            (public/(cid+".jsonl")).write_text("".join(json.dumps(r)+"\n" for r in observed))
            (private/(cid+".json")).write_text(json.dumps(dict(saturated=sat,delayed=delay,gap=gap,
                transitions=truth,state_journal=state_journal)))
        finally:
            for _,pipe,proc in actors:
                pipe.send((-1,None))
                proc.join(5)
                pipe.close()
                if proc.is_alive():
                    proc.kill()
                    proc.join()

def decide(rows):
    if not any(r["message"]=="timeout" for r in rows):
        return "healthy"
    steps=[r["timestamp"] for r in rows if r["message"]=="dequeue"]
    if not steps:
        return "abstain"
    return "worker" if min(steps)>2 else "acknowledgment"
