"""Render the one-page research note and the extended study from audited trials."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D

from analyze import checked, summary, read, HERE

ink, muted, teal, gray, red = "#162E40", "#435C6D", "#006961", "#D5E1E3", "#943D20"
plt.rcParams.update({"pdf.fonttype": 42, "font.family": "DejaVu Sans"})
fig = plt.figure(figsize=(8.5, 11))
def label(x, y, text, fs=10, color=ink, bold=False, **kw):
    fig.text(x/612, 1-y/792, text, fontsize=fs, color=color, va="top",
             weight="bold" if bold else "normal", linespacing=1.42, **kw)
def line(y):
    fig.add_artist(Line2D([44/612, 568/612], [1-y/792]*2, color=gray, linewidth=0.9))

rows = checked("order")
values = {(r["layout"], r["mode"]): r for r in summary(rows)}
diag = {r["layout"]: r for r in read(HERE/"diagnostics.jsonl") if r["exists"]}
label(44, 32, "ARCHIVE TRIAGE     /     SYSTEMS RESEARCH NOTE", 9, teal, True)
label(568, 32, "Mohammed Batis    ·    December 2026", 9, muted, ha="right")
line(53)
label(44, 67, "When can a log query skip an archive?", 21, ink, True)
label(44, 104, "A field check reduced median search time from 4.58 s to 0.36 s on ordered logs.\nWith the same records interleaved, the two queries took 4.56 s and 4.37 s.", 11.3)
label(44, 158, "The experiment", 12, teal, True)
label(44, 180, "Archive Triage counts errors for six services in RCAEval incidents using YScope’s clp-s and a\nRust reducer. Each requested error label implies a service field. After verifying that rule on the\ninputs, I added a field-existence check to the query. Both queries must return identical counts.", 10)
label(44, 240, "Median batch time by input layout", 12, teal, True)
label(44, 263, "Two incidents per batch. Three batches per condition, one CPU, 96 MiB and a 12 s deadline.", 9.2, muted)
label(44, 292, "Layout / target", 9, muted, True)
label(191, 292, "Original query", 9, muted, True)
label(300, 292, "With field check", 9, teal, True)
label(563, 292, "Archives skipped¹", 9, muted, True, ha="right")
line(310)
for i, (key, name) in enumerate([("native16", "Ordered / 16 MiB"), ("mixed16", "Interleaved / 16 MiB"),
                                 ("native64", "Ordered / 64 MiB"), ("group64", "Grouped / 64 MiB")]):
    y = 325 + 47*i
    label(44, y+3, name, 9.4, ink, True)
    d = diag[key]
    label(563, y+3, f"{d['schema_skips']} of {d['archives']}", 10, ink, ha="right")
    for j, (mode, color) in enumerate([("fused", muted), ("exists", teal)]):
        row = values[key, mode]
        h = y + j*15
        if row["exact"] == 3:
            length = row["ms"] / 20
            fig.add_artist(Line2D([191/612, (191+length)/612], [1-h/792]*2, color=color,
                                  linewidth=7, solid_capstyle="butt"))
            label(197+length, h-5, f"{row['ms']/1000:.2f} s", 9, color, True)
        else:
            assert row["oom"] == 3
            if key == "native64":
                if j == 0:
                    label(191, h+2, "Both queries exceeded memory in every batch", 8.7, red)
            else:
                label(191, h-5, "Original query exceeded memory in every batch", 8.7, red)
    line(y+31)
label(44, 507, "¹ Separate CLP diagnostic for one incident. All probes returned 131 matches. Targets refer to encoded\n   data before compression. Ordered inputs contain long runs of background events without a service field.", 8.6, muted)
label(44, 553, "What explains the difference?", 12, teal, True)
label(44, 575, "CLP can reject incompatible schemas before loading dictionaries. Interleaving placed the service\nfield in every archive. Grouping records by field presence restored pruning at a 64 MiB target,\nbut added 6.0 s of partitioning during ingestion. The 64 MiB ordered query still ran out of memory\neven after skipping 15 archives. The remaining archives matter too.", 9.9)
label(44, 650, "When the shortcut is unsafe", 12, teal, True)
label(44, 672, "In a controlled test, deleting the service field silently reduced the result from two errors to one.\nA prototype falls back to the original query when the service rule fails. The next test is to vary field\noverlap on a second application. All six incidents here came from one application.", 9.8)
line(738)
label(44, 750, "Wang et al.   /   µSlope, OSDI 2024", 8.6, teal, url="https://www.usenix.org/conference/osdi24/presentation/wang-rui")
label(568, 750, "CLP core v0.14.1    ·    WSL2    ·    Exploratory study", 8.6, muted, ha="right")
fig.savefig(HERE / "Archive Triage - Research Note.pdf", metadata={"Author":"Mohammed Batis","Title":"Archive Triage | When can a log query skip an archive?"})
first = fig
fig = plt.figure(figsize=(8.5, 11))
label(44, 32, "ARCHIVE TRIAGE     /     FOLLOW-UP EXPERIMENT", 9, teal, True)
label(568, 32, "Mohammed Batis    ·    December 2026", 9, muted, ha="right")
line(53)
label(44, 67, "When is a full scan cheaper?", 21, ink, True)
label(44, 105, "An index saved time when errors were concentrated. When errors appeared in\n13 of 18 archives, querying each candidate separately cost more than a full scan.", 11.1)
label(44, 157, "Same records, different locations", 12, teal, True)
label(44, 178, "I kept 214.3 MB of input and 18 archives fixed. Moving 72 non-error events into 12 background\narchives erased most of the field check’s advantage. A small index records the error labels present\nin each archive by incident ID. It stores no counts. I then varied how widely the errors were spread.", 9.9)
label(44, 242, "Median time per two-incident batch (ms)", 11.5, teal, True)
stats = {(r["layout"],r["mode"]):r["ms"] for r in summary(checked("policy"))}
axis = fig.add_axes([.133,.438,.756,.186])
names = ["all", "errors1", "errors3", "errors6", "spread"]
xs = [1, 2, 4, 7, 13]
for mode, name, color, symbol in [("mark_index","Index",teal,"o"),("fused","Full scan",muted,"s")]:
    ys = [stats[n,mode] for n in names]
    axis.plot(xs,ys,color=color,marker=symbol,markersize=6,lw=2)
    axis.text(13.4,ys[-1],name,fontsize=9,weight="bold",va="center",color=color)
    for x,y in zip(xs,ys):
        axis.annotate(str(round(y)),(x,y),xytext=(0,8 if mode=="fused" or x==13 else -15),
                      textcoords="offset points",ha="center",color=color,fontsize=8.5)
axis.set(xlim=(.4,15.3),ylim=(-40,1180),xticks=xs,yticks=[0,300,600,900])
axis.spines[:].set_visible(False)
axis.tick_params(length=0, pad=5, labelsize=9, colors=muted)
axis.grid(axis="y",color=gray,lw=.7)
axis.set_axisbelow(True)
axis.set_xlabel("Candidate archives per incident",color=ink,fontsize=9.4,labelpad=6)
label(44, 488, "Each point is the median of three batches. Separate CLP processes searched each selected archive.\nA full scan launched one process per incident. Lines connect measured conditions only.", 8.7, muted)
line(527)
label(44, 545, "A simple rule missed useful cases", 12, teal, True)
label(44, 568, "I tried using the index only when it identified one archive. This avoided 13 separate launches, but\nwith four candidates it took 691 ms compared with 367 ms for indexed retrieval. The crossover\ndepends on process startup, archive size and query work. It needs testing with a persistent engine.", 9.9)
label(44, 633, "What a deployment would have to pay", 12, teal, True)
label(44, 656, "The combined service and label catalog took 1.27–1.36 s to build in the first comparison. All 105\nfollow-up batches returned exact counts. The six incidents and synthetic ordering limit generality.\nThe next test should charge for index maintenance and measure a second application with natural\nservice overlap and unseen queries.", 9.8)
line(738)
label(44, 750, "Archive Triage    /    Layout and index experiments", 8.6, teal)
label(568, 750, "CLP core v0.14.1    ·    WSL2    ·    96 MiB", 8.6, muted, ha="right")
with PdfPages(HERE / "Archive Triage - Extended Study.pdf", metadata={"Author":"Mohammed Batis","Title":"Archive Triage | Layout and index experiments"}) as report:
    report.savefig(first)
    report.savefig(fig)
