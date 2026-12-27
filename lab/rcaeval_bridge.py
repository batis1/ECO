"""Trust boundary for an official exported task; use upstream exporter and scorer unchanged."""
import argparse
import json
from pathlib import Path

def task_view(task_dir, known_onset=False):
    task=json.loads((task_dir/"task.json").read_text())
    view={k:task[k] for k in ("case_id","candidate_services")}
    if known_onset:
        view.update(inject_time=task["inject_time"],standard_window=task["standard_window"])
    return view

def write_prediction(task_dir,ranks,calls,pred_file):
    view=task_view(task_dir)
    if any(s not in view["candidate_services"] for s in ranks):
        raise ValueError("service outside upstream candidate set")
    # Accept only a detached export, never an arbitrary path from case metadata.
    cid=view["case_id"]
    if not cid or any(not (c.isalnum() or c=="-") for c in cid): raise ValueError("invalid case ID")
    name=pred_file.name+".trajectories/"+cid+".jsonl"
    log=pred_file.parent/name
    log.parent.mkdir(exist_ok=True)
    with log.open("x") as f:
        for call in calls:
            f.write(json.dumps(dict(call,type="tool_call"))+"\n")
    with pred_file.open("a") as f:
        f.write(json.dumps(dict(case_id=cid,ranks=ranks,model="archive-triage",trajectory=name,
                                usage=dict(tool_calls=len(calls))))+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("task_dir",type=Path)
    p.add_argument("--known-onset",action="store_true")
    p.add_argument("--submission",type=Path,help="JSON with ranks and calls from the investigation")
    p.add_argument("--predictions",type=Path)
    a=p.parse_args()
    if a.submission:
        if not a.predictions: p.error("--predictions required")
        s=json.loads(a.submission.read_text())
        write_prediction(a.task_dir,s["ranks"],s["calls"],a.predictions)
    else:
        print(json.dumps(task_view(a.task_dir,a.known_onset)))
