"""One-page note for the shipped frozen experiment."""
from audit import audit,HERE
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
data=audit()
plt.rcParams.update({"pdf.fonttype":42,"font.family":"DejaVu Sans"})
fig=plt.figure(figsize=(8.5,11))
ink,mid,teal,rule="#172E40","#445C70","#00695E","#CBD8DD"
def text(x,y,s,size=10,c=ink,b=False,**kw):
    fig.text(x/612,1-y/792,s,va="top",fontsize=size,color=c,weight="bold" if b else "normal",linespacing=1.4,**kw)
def line(y):
    fig.add_artist(Line2D([43/612,569/612],[1-y/792]*2,color=rule,linewidth=.85))
text(43,30,"ARCHIVE TRIAGE    /    NATIVE C++ STUDY",9,teal,True)
text(569,30,"Mohammed Batis    /    Independent research",9,mid,ha="right")
line(50)
text(43,70,"Does adaptive routing beat fixed blocking?",19,ink,True)
text(43,108,"Across 37.3 million records, a fixed two-level index matched or beat adaptive routing.\nOn the fresh Thunderbird test, the median totals differed by just two nanoseconds.",10.8)
text(43,158,"Experiment",12,teal,True)
text(43,180,"I extended the CLP-S archive reader to decode event IDs, row positions and message lengths\nonce per session. Each query counts one event within an inclusive row interval and applies a\nminimum message length. Six strategies shared the same in-memory data and exact shortcuts.",10)
text(43,244,"Median time for 144 queries after loading the index",12,teal,True)
cols=[43,215,306,400,484,563]
for x,t in zip(cols,["Dataset","Records","Fixed (µs)","Local (µs)","Setup (s)","Arrays (MiB)"]):
    text(x,271,t,9,mid,True,ha="left" if x==43 else "right")
line(288)
for i,r in enumerate(data):
    for x,t in zip(cols,[r["data"],f"{r['rows']:,}",f"{r['S']*1000:,.2f}",f"{r['T']*1000:,.2f}",f"{r['setup_s']:.2f}",f"{r['arrays_mib']:.1f}"]):
        text(x,299+24*i,t,9.8,ink,x==43,ha="left" if x==43 else "right")
line(367)
text(43,378,"Each total sums nine-pass per-query medians, then takes the median of five processes. Setup includes\nreading archives and building the index. Array storage includes all tested strategies and excludes decoder\nworkspace. The stock command-line tool served as a correctness check only.",8.8,mid)
text(43,440,"Why the choice rarely mattered",12,teal,True)
text(43,462,"The fixed plan checks groups of 8,192 event occurrences, then blocks of 256. The local plan\nskips block checks if the bounds prove every block needs scanning. Shared shortcuts already\nanswered 288 of 432 cases. The local plan used its direct scan in just 35 cases, sometimes\nalongside blocking. There was little opportunity to recover the extra decision cost.",10)
text(43,546,"How the comparison was controlled",12,teal,True)
text(43,569,"The first model used Hadoop and OpenSSH for calibration. BGL and Spark informed the local\nrule. I froze the second comparison before testing Thunderbird. All 116,640 timed counts matched\nthe row oracle. Repeated timings share inputs and do not constitute independent workloads.",10)
text(43,638,"Next research question",12,teal,True)
text(43,660,"Can a memory budget determine which event groups justify materialization? Measure cold-start\ncost, reuse and tail latency against fixed blocking under identical memory limits. The warm-query\nresults alone do not establish an end-to-end speedup.",10)
line(731)
text(43,745,"Jiang et al., ISSTA 2024",8.5,teal,url="https://doi.org/10.1145/3650212.3652123")
text(180,745,"Loghub-2.0",8.5,teal,url="https://github.com/logpai/Loghub-2.0")
text(277,745,"CLP v0.14.1",8.5,teal,url="https://github.com/y-scope/clp/releases/tag/v0.14.1")
text(569,745,"Linux on WSL2    /    One CPU",8.5,mid,ha="right")
fig.savefig(HERE/"Native CLP Study.pdf",metadata={"Author":"Mohammed Batis","Title":"Archive Triage | Native CLP-S study"})
