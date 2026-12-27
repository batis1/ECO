"""Fit only on training incidents, choose comparators on validation, score test once."""
from pathlib import Path
import math,json,sys,statistics
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.tree import DecisionTreeRegressor
from policies import SERVICES,marks

def read(p):return [json.loads(x) for x in p.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
def dump(p,obj):p.write_text(json.dumps(obj,indent=2,allow_nan=False))
def main(root):
    layout={x["layout"]:x["archives"] for x in read(root/"layouts.jsonl")}
    trials=read(root/"trials.jsonl")
    meta=[]
    for r in trials:
        a=layout[r["layout"]]
        sizes=[sum(z["size"] for z in a if c in z["owners"] and set(SERVICES[:r["width"]])&set(z["owners"][c])) for c in r["cases"]]
        s=sum(z["size"] for z in a)
        jobs=(r["result"] or {}).get("jobs",[])
        meta.append(dict(**{k:r[k] for k in ("split","layout","mode","width","kind","cores","concurrency","warm","repeat","contract","exit","cpu_ms","elapsed_ms","peak_bytes","pre_resident","post_resident","throttled_us")},
            ok=r.get("correct",False),ratio=s/r["max_bytes"],overlap=np.mean(sizes)/s,shards=len(a),
            process_read=(r["result"] or {}).get("proc_read_bytes"),device_read=sum(r["device_read_bytes"].values()) if r["device_read_bytes"] else None,
            meta_ms=sum(j["metadata_ms"] for j in jobs),wait_ms=max((j["wait_ms"] for j in jobs),default=None),
            peak_mib=r["peak_bytes"]/2**20,objective=r["elapsed_ms"] if r.get("correct") else 12000.))
    df=pd.DataFrame(meta)
    df.to_csv(root/"physical.csv",index=False)
    base=df.query("cores==1 and concurrency==1 and width==6 and kind=='error' and contract=='presence' and warm==False and repeat==0").copy()
    study=base.query("mode!='summary'").copy()
    keys=["ratio","overlap","shards"]
    def train_choose(depth):
        pred=study.copy()
        for mode,g in study.groupby("mode"):
            tr=g[g.split=="train"]
            fit=DecisionTreeRegressor(max_depth=depth,min_samples_leaf=2,random_state=73).fit(tr[keys],np.log(tr.objective))
            pred.loc[g.index,"forecast"]=np.exp(fit.predict(g[keys]))
        return pred.loc[pred.groupby(["split","layout"]).forecast.idxmin()].copy()
    options=[train_choose(d) for d in (1,2)]
    select=min(range(2),key=lambda i:options[i].query("split=='val'").objective.sum())
    chosen=options[select].query("split=='test'").copy()
    static=study.query("split=='val'").groupby("mode").objective.sum().idxmin()
    test=study.query("split=='test'")
    staticrows=test[test["mode"]==static]
    ora=test.loc[test.groupby("layout").objective.idxmin()]
    series=[]
    for name,g in [("train_fit",chosen),("validation_static",staticrows),("hindsight",ora)]:
        for _,r in g.iterrows():series.append(dict(policy=name,layout=r.layout,mode=r["mode"],loss_ms=r.objective,success=bool(r.ok)))
    pd.DataFrame(series).to_csv(root/"selection.csv",index=False)
    # Intake cost is measured independently of any held-out diagnostic answer.
    # One build covers both test cases and any subsequent repeats of this schema.
    intake=json.loads((root/"intake.json").read_text())["wall_ms"]
    reuse_rows=[]
    for n in (1,4,16,64):
        frame=base.copy()
        frame["amortized"]=frame.objective+np.where(frame["mode"]=="summary",intake/n,0.)
        for mode,g in frame.groupby("mode"):
            tr=g[g.split=="train"]
            model=DecisionTreeRegressor(max_depth=select+1,min_samples_leaf=2,random_state=73).fit(tr[keys],np.log(tr.objective))
            frame.loc[g.index,"exante"]=np.exp(model.predict(g[keys]))+(intake/n if mode=="summary" else 0)
        hold=frame.query("split=='test'")
        static_all=frame.query("split=='val'").groupby("mode").amortized.sum().idxmin()
        for name,g in [("train_fit",hold.loc[hold.groupby("layout").exante.idxmin()]),("validation_static",hold[hold["mode"]==static_all]),
                       ("hindsight",hold.loc[hold.groupby("layout").amortized.idxmin()])]:
            for _,rr in g.iterrows():
                reuse_rows.append(dict(reuse_batches=n,policy=name,layout=rr.layout,mode=rr["mode"],success=rr.ok,loss_ms=rr.amortized))
    pd.DataFrame(reuse_rows).to_csv(root/"reuse-selection.csv",index=False)
    labels=json.loads((root/"evaluator.json").read_text())["labels"]
    vectors={}
    for r in trials:
        if r.get("correct") and r["width"]==6 and r["kind"]=="error" and r["contract"]=="presence":
            for j in r["result"]["jobs"]:
                assert vectors.setdefault(j["cid"],j["vector"])==j["vector"]
    scores=[]
    for c in ("i2","i3","i4","i5"):
        dist={k:sum(a!=b for a,b in zip(vectors[k],vectors[c])) for k in ("i0","i1")}
        # Unit pseudocount per service plus one vote per nearest training incident.
        votes=np.ones(len(SERVICES))
        for k,d in dist.items():
            if d==min(dist.values()):votes[SERVICES.index(labels[k])]+=1
        probs=votes/votes.sum()
        guess=SERVICES[int(probs.argmax())] if sum(votes==votes.max())==1 else None
        truth=SERVICES.index(labels[c])
        scores.append(dict(case=c,split="val" if c in ("i2","i3") else "test",truth=labels[c],guess=guess,vector=vectors[c],
            probabilities=dict(zip(SERVICES,probs)),confidence=float(probs.max()),correct=guess==labels[c],
            brier=float(sum((probs-np.eye(len(votes))[truth])**2)),logloss=-math.log(probs[truth])))
    dump(root/"diagnosis.json",scores)
    life=read(root/"lifecycle.jsonl")
    prep={(r["layout"],r["method"]):r["result"]["wall_ms"] for r in life if r["exit"]==0}
    frontier=[]
    for l,g in base.query("split=='test' and ok").groupby("layout"):
        cols=["elapsed_ms","cpu_ms","peak_bytes"]
        if g.device_read.notna().all():cols.append("device_read")
        for _,r in g.iterrows():
            v=g[cols].le(r[cols]).all(axis=1)&g[cols].lt(r[cols]).any(axis=1)
            cold=g[g["mode"]!="summary"]
            domin=cold[cold[cols].le(r[cols]).all(axis=1)&cold[cols].lt(r[cols]).any(axis=1)]
            frontier.append(dict(layout=l,mode=r["mode"],online_dominated_by=" ".join(g.loc[v,"mode"]),unprepared_dominated_by=" ".join(domin["mode"])))
    pd.DataFrame(frontier).to_csv(root/"frontier.csv",index=False)
    breaks=[]
    for l,g in base.query("split=='test'").groupby("layout"):
        q=g.set_index("mode")
        fast=q.loc[static,"elapsed_ms"] if q.loc[static,"ok"] else None
        lookup=q.loc["summary","objective"]
        cost=prep.get((l,"full"))
        breaks.append(dict(layout=l,batch_ms=fast,lookup_ms=lookup,build_ms=cost,
            break_even_batches=math.ceil(cost/(fast-lookup)) if cost and fast and fast>lookup else None))
    pd.DataFrame(breaks).to_csv(root/"break-even.csv",index=False)
    fig,axes=plt.subplots(3,3,figsize=(15,12),layout="constrained")
    ax=axes.ravel()
    palette=dict(zip(sorted(base["mode"].unique()),plt.get_cmap("tab10").colors))
    for mode,g in base.query("split=='test' and ok").groupby("mode"):
        col=palette[mode]
        for i,x in enumerate(["cpu_ms","peak_mib","overlap","ratio"]):
            ax[i].scatter(g[x],g.elapsed_ms,s=22,c=[col],label=mode,alpha=.8)
    for i,x in enumerate(["CPU (ms)","Cgroup peak (MiB)","Mean candidate fraction by bytes","Compressed bytes / memory.max"]):
        ax[i].set(xlabel=x,ylabel="Batch latency (ms)",yscale="log")
    ax[3].axvline(1,color=".5",ls=":")
    failures=base.query("split=='test' and not ok")
    for i,key in [(2,"overlap"),(3,"ratio")]:
        ax[i].scatter(failures[key],failures.elapsed_ms,color="black",marker="x",s=15,alpha=.4)
        ax[i].set_title("Crosses show time to failed exit",fontsize=9)
    for mode,g in df.query("layout=='small-mixed' and split=='test' and cores==2 and ok and width==6 and kind=='error' and contract=='presence'").groupby("mode"):
        ax[4].plot(g.concurrency,2000/g.elapsed_ms,"o-",c=palette[mode])
    ax[4].set(xlabel="Concurrent investigations (2 CPUs, small)",ylabel="Investigations/s",xticks=[1,2])
    for b in breaks:
        if b["build_ms"] and b["batch_ms"]:
            n=np.array([1,2,5,10,25,100,500])
            ax[5].plot(n,(b["build_ms"]/n+b["lookup_ms"])/b["batch_ms"],label=b["layout"])
    ax[5].axhline(1,ls=":",color=".5")
    ax[5].set(xscale="log",yscale="log",xlabel="Two-investigation batches per build",ylabel="Summary / static amortized latency")
    quality=np.mean([r["correct"] for r in scores if r["split"]=="test"])
    for mode,g in base.query("split=='test' and ok").groupby("mode"):
        ax[6].scatter(g.cpu_ms.mean(),quality,color=palette[mode])
    ax[6].set(xlabel="Mean CPU per successful batch (ms)",ylabel="Test accuracy given retrieval (2 cases)",ylim=(-.05,1.05))
    pol=pd.DataFrame(series).groupby("policy").loss_ms.sum()
    ax[7].barh(pol.index,pol.values,color="#437e86")
    ax[7].set(xlabel="Seven test batches, total loss (ms)")
    failed=df.groupby("mode").ok.apply(lambda s:(~s).sum())
    ax[8].barh(failed.index,failed.values,color="#af6651")
    ax[8].set(xlabel="Unsuccessful batches, all conditions")
    handles,labs=ax[0].get_legend_handles_labels()
    fig.legend(handles,labs,loc="outside upper center",ncol=8)
    fig.savefig(root/"crossovers.png",dpi=150)
    plt.close(fig)
    if (root/"confirm.jsonl").exists():
        rows2=[r for r in trials if r["layout"] in ("near-mixed","near-eight") and r["split"]=="test" and
               r["width"]==6 and r["mode"] in ("unique","fused") and r["contract"]=="presence"]
        rows2+=read(root/"reshape.jsonl")+read(root/"confirm.jsonl")
        fig2,panels=plt.subplots(1,2,figsize=(11,4.5),layout="constrained")
        for i,mode in enumerate(("unique","fused")):
            a=panels[i]
            counts={}
            for r in rows2:
                if r["mode"]!=mode:continue
                n={"near-mixed":4,"near-eight":8}.get(r["layout"],32)
                visit=counts.get(n,0)
                counts[n]=visit+1
                offset=(visit-1)*.08 if n==32 else 0
                idx={4:0,8:1,32:2}[n]+offset
                ok=r.get("correct",False)
                style=("o","#12695c") if ok else ("x","#a34334")
                a.scatter(idx,r["elapsed_ms"]/1000,marker=style[0],color=style[1],s=70)
                if r["pre_resident"]>0:a.annotate("resident", (idx,r["elapsed_ms"]/1000),xytext=(-32,-16),textcoords="offset points",fontsize=8)
            a.axhline(12,color=".5",ls=":")
            a.set(xticks=[0,1,2],xticklabels=["4","8","32"],xlabel="Physical shards in near-mixed layout",ylabel="Batch time to result or failure (s)",title={"unique":"Native distinct","fused":"Fused projection"}[mode],ylim=(0,14))
        fig2.suptitle("Exact results (circles) and failed attempts (crosses) under 96 MiB")
        fig2.savefig(root/"shard-confirmation.png",dpi=150)
        plt.close(fig2)
    dump(root/"conclusions.json",dict(rows=len(df),success=int(df.ok.sum()),wrong=sum(r["exit"]==0 and not r.get("correct") for r in trials),
        selected_depth=select+1,static=static,loss=pol.to_dict(),repeats=df.query("repeat==1").shape[0],failures=failed.to_dict()))
if __name__=="__main__":main(Path(sys.argv[1]))
