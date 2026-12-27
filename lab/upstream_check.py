"""Trusted evaluator for an isolated one-case exporter namespace, not a full-suite case ID."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import pyarrow.parquet as pq
from RCAEval.agent.export import export
from RCAEval.agent.toolkit import CaseToolkit
from RCAEval.agent.predictions import run
from RCAEval.benchmark.scoring import to_service
from rcaeval_bridge import task_view,write_prediction

def main(logs,metrics,onset,output):
    output.mkdir(parents=True,exist_ok=False)
    for p,d in zip([logs,metrics,onset],["e1a25e50c8b0beae4b2886df54d86d2f28877d0b611fed98411e9c0b0c77dad3",
                "f46b3d354b234e37c424f54a005329b61aac83d15dcdd46b5642e55f390ab25a",
                "c17fcaa1047c07738176849000c1b88e1f0ddda57a2a73a42ab0c8c58c83e0a3"]):
        if hashlib.sha256(p.read_bytes()).hexdigest()!=d: raise ValueError("unexpected evaluator input")
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        case=root/"source/checkoutservice_cpu/1"
        case.mkdir(parents=True)
        pq.read_table(logs).to_pandas().to_csv(case/"logs.csv",index=False)
        pq.read_table(metrics).to_pandas().to_csv(case/"simple_metrics.csv",index=False)
        (case/"inject_time.txt").write_bytes(onset.read_bytes())
        tasks,_=export("re2-ob",str(root/"export"),copy=True,download=False,data_root=str(root/"source"))
        blind=next((Path(tasks)/"cases").iterdir())
        assert "inject_time" not in task_view(blind)
        tk=CaseToolkit(str(blind))
        got=tk.call("rank_anomalies",{"modality":"metrics","top_k":10})
        if "error" in got: raise ValueError(got["error"])
        ranks=list(dict.fromkeys(to_service(x["name"]) for x in got["ranked"]))
        extra=tk.call("search_logs",{"service":ranks[0],"limit":2})
        if "error" in extra: raise ValueError(extra["error"])
        pred=output/"predictions.jsonl"
        write_prediction(blind,ranks,tk.calls,pred)
        row=json.loads(pred.read_text())
        row["model"]="upstream-baro/known-onset/service-projection"
        pred.write_text(json.dumps(row)+"\n")
        run(str(pred),tasks_dir=tasks,json_out=str(output/"score.json"))
if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
