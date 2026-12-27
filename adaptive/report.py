"""Render the report from the real paired trials, with application-level resampling."""
from itertools import product
import json
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D

from audit import HERE, TEST, audit, summarize, load

audit(HERE/"heldout")
tables = [[summarize(HERE/f,n) for n in TEST] for f in ("heldout","stress")]
combined = [{k:a[k]+b[k] for k in ("native","aggregate","adaptive","queries","wins","no_clp","scope","batch","full")}
            for a,b in zip(*tables)]
def total(k):
    return sum(r[k] for r in combined)
def sensitivity(method):
    ratios = [sum(combined[i][method] for i in p)/sum(combined[i]["adaptive"] for i in p)
              for p in product(range(len(TEST)), repeat=len(TEST))]
    cuts = st.quantiles(ratios,n=1000,method="inclusive")
    return cuts[24], cuts[974]

native_ci, fixed_ci = sensitivity("native"),sensitivity("aggregate")
plt.rcParams.update({"pdf.fonttype":42, "font.family":"DejaVu Sans"})
ink, mid, teal, red, gray = "#172E40","#455B6F","#006A60","#A23F1C","#CDDCE2"
def label(x,y,s,fs=10,c=ink,b=False,**kw):
    fig.text(x/612,1-y/792,s,fontsize=fs,color=c,weight="bold" if b else "normal",
             linespacing=1.42,va="top",**kw)
def rule(y):
    fig.add_artist(Line2D([42/612,570/612],[1-y/792]*2,color=gray,linewidth=.8))
def init(page):
    global fig
    fig=plt.figure(figsize=(8.5,11))
    label(42,30,"ARCHIVE TRIAGE     /     EXPERIMENTAL SYSTEMS",9,teal,True)
    label(570,30,"Mohammed Batis     /     Independent research",9,mid,ha="right")
    rule(50)
    rule(740)
    label(42,751,"CLP-S v0.14.1     /     Loghub-2.0     /     Linux on WSL2",8.8,mid)
    label(570,751,f"{page}   /   2",9,teal,True,ha="right")

with PdfPages(HERE/"Archive Triage - Adaptive Query Study.pdf",
        metadata={"Author":"Mohammed Batis","Title":"Archive Triage | Adaptive queries on compressed logs"}) as pdf:
    init(1)
    label(42,67,"When can a log query avoid a scan?",21,ink,True)
    label(42,106,f"Across six held-out systems, precomputed event statistics and adaptive routing\nreduced total query time from {total('native')/1000:.3f} s to {total('adaptive')/1000:.3f} s. Using the same statistics with a fixed\nrouting strategy took {total('aggregate')/1000:.3f} s. Most of the gain came from the statistics.",11)
    label(42,172,"Query time by application",12,teal,True)
    label(42,193,"Sum of median times for 40 query cases per application, in milliseconds. Lower is better.",9.4,mid)
    axis=fig.add_axes([.207,.458,.66,.235])
    ys=list(range(len(TEST)))
    for key,delta,color,title in [("native",-.17,mid,"Native CLP"),("adaptive",.17,teal,"Adaptive")]:
        vals=[r[key] for r in combined]
        axis.barh([y+delta for y in ys],vals,height=.26,color=color,label=title)
        for y,v in zip(ys,vals):
            axis.text(v+18,y+delta,f"{v:,.0f}",va="center",fontsize=8.6,color=color)
    axis.set(yticks=ys,yticklabels=TEST,xticks=[0,300,600,900,1200],xlim=(0,1400))
    axis.invert_yaxis()
    axis.spines[:].set_visible(False)
    axis.set_axisbelow(True)
    axis.grid(axis="x",color=gray,lw=.6)
    axis.tick_params(length=0,labelsize=9,pad=7,colors=mid)
    axis.legend(ncol=2,loc="lower left",bbox_to_anchor=(-.02,.985),frameon=False,fontsize=9)
    label(42,467,"What the system does",12,teal,True)
    label(42,489,"For each event code in each archive, the index stores a count, first and last record positions,\nand minimum and maximum message lengths. These bounds can prove that no rows qualify\nor that every row of an event qualifies. Only unresolved cases need a CLP search.",10)
    label(42,550,"Where the improvement held",12,teal,True)
    label(42,572,f"The optimizer beat native CLP on {total('wins')} of {total('queries')} query cases. The index answered {total('no_clp')} cases without\nlaunching CLP. In the remainder, routing chose {total('scope')} single-archive searches, {total('batch')} subset searches\nand {total('full')} full scans. The full scans discarded partial counts to avoid double counting.",10)
    label(42,633,"What the evidence supports",12,teal,True)
    label(42,655,"All timed counts agreed with source records. The index helps repeated event-count queries\non sealed logs. The routing rule alone showed no consistent advantage over a fixed strategy.\nThese measurements do not establish gains for free-text search or fault diagnosis.",10)
    pdf.savefig(fig)
    init(2)
    label(42,67,"How the comparison was tested",20,ink,True)
    label(42,104,"Hadoop was reserved for calibration. Six separate applications supplied 1,663,548 held-out\nrecords. The query engine used existing Loghub event labels and a synthetic clock based on\nsource order. Each query counted one event in an interval with a minimum UTF-8 message size.",10)
    label(42,166,"Results by workload",12,teal,True)
    label(42,187,"Ratios divide baseline time by adaptive time. Values above 1 favour the adaptive plan.",9.3,mid)
    cols=[42,236,329,432,563]
    for x,h in zip(cols,["Application","Balanced¹","Frequent²","Fixed³","Index size⁴"]):
        label(x,215,h,9.2,mid,True,ha="left" if x==42 else "right")
    rule(233)
    for i,(name,a,b,c) in enumerate(zip(TEST,*tables,combined)):
        y=241+i*22
        label(42,y,name,9.6,ink,True)
        for x,val in zip(cols[1:4],[a["native_ratio"],b["native_ratio"],c["aggregate"]/c["adaptive"]]):
            label(x,y,f"{val:.3f}×",9.6,teal if val>=1 else red,ha="right")
        label(cols[4],y,f"{a['overhead']:.2f}%",9.6,ink,ha="right")
    rule(374)
    label(42,385,"¹ 16 cases per application covering common, middle-ranked and rare events, plus size filters.\n² 24 cases per application sampled by event occurrence with four window widths. Both use native CLP.\n³ Combined ratio using the same statistics with a fixed batched search of unresolved archives.\n⁴ Serialized index bytes relative to the 16 compressed archives. Build time was 437 ms across all six systems.",8.55,mid)
    label(42,455,"Controls and uncertainty",12,teal,True)
    label(42,477,"Five randomized trials per case and method followed a warm-up. Native CLP counted directly on\nthe same 16 archives and on a single archive. The 16-archive layout was faster on every workload.\nTimings include planning, process startup and result parsing. They exclude ingestion, initial index\nvalidation and event labelling. A second pass under a 96 MiB limit returned all 480 counts correctly.",9.7)
    label(42,552,f"Resampling whole applications gave a central 95% range of {native_ci[0]:.2f}–{native_ci[1]:.2f}× against native CLP and\n{fixed_ci[0]:.3f}–{fixed_ci[1]:.3f}× against fixed routing. With six systems, these ranges describe sensitivity to the mix\nof applications. They do not predict performance on an unseen production workload.",9.7)
    label(42,610,"Next experiment",12,teal,True)
    label(42,632,"Test a persistent CLP worker against the same query mix to separate process startup from search.\nUse natural timestamps and delayed records, then measure the cost of keeping summaries valid.",9.7)
    label(42,690,"Sources and software",9,mid,True)
    for x,title,url in [(42,"Jiang et al., ISSTA 2024","https://doi.org/10.1145/3650212.3652123"),
                        (175,"Loghub-2.0","https://github.com/logpai/Loghub-2.0"),
                        (260,"CLP release","https://github.com/y-scope/clp/releases/tag/v0.14.1"),
                        (345,"Wang et al., µSlope, OSDI 2024","https://www.usenix.org/conference/osdi24/presentation/wang-rui")]:
        label(x,709,title,8.6,teal,url=url)
    pdf.savefig(fig)
