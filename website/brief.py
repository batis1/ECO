"""Run in website/ on Windows with PyMuPDF installed."""
from pathlib import Path
import csv
import fitz

doc = fitz.open()
page = doc.new_page(width=612, height=792)
fonts = {}
for key, suffix in [('R',''),('B','bd'),('I','i')]:
    file = 'C:/Windows/Fonts/times'+suffix+'.ttf'
    fonts[key] = fitz.Font(fontfile=file)
    page.insert_font(fontname=key, fontfile=file)

def put(x,y,s,size=11,font='R',align='left'):
    width=fonts[font].text_length(s,fontsize=size)
    x-=width*{'left':0,'center':.5,'right':1}[align]
    page.insert_text((x,y),s,fontname=font,fontsize=size,color=(.06,.06,.06))

def paragraph(x,y,s,w=241):
    line=''
    for word in s.split():
        new=(line+' '+word).strip()
        if fonts['R'].text_length(new,fontsize=11)>w:
            put(x,y,line)
            line=word
            y+=14
        else:
            line=new
    put(x,y,line)
    return y

def rule(x,y,end,weight=.6):
    page.draw_line((x,y),(end,y),width=weight,color=(.18,)*3)

def read(folder):
    with open('../adaptive/'+folder+'/summary.csv') as f:
        return {r['dataset']:r for r in csv.DictReader(f)}
a,b=read('heldout'),read('stress')
rows=[(n.replace('Zookeeper','ZooKeeper'),*[float(a[n][k])+float(b[n][k]) for k in ['native','aggregate','adaptive']]) for n in a]
total=[sum(r[i] for r in rows) for i in [1,2,3]]
put(306,62,'ECO: An Event Count Optimizer',23,'B','center')
put(306,88,'for Compressed Log Archives',23,'B','center')
put(306,116,'Mohammed Batis',13,'R','center')
rule(54,134,558)
print(paragraph(54,157,'How often can a log archive answer a query without a scan? ECO stores the count, position range and message length bounds for each event. These bounds let it reject an archive, add the full event count or ask CLP-S to check the remaining records.'))
print(paragraph(317,157,'Across six systems, ECO answered 96 of 240 queries from the index alone. It reduced total query time by 52.7% relative to native CLP-S. With the same index, switching from fixed batching to query routing saved 1.5%. The index accounted for most of the gain.'))
for x,t in [(54,'System'),(152,'Query time (ms)')]:
    put(x,260,t,10,'B')
for x,t in zip([391,449,499,558],['Native','Fixed','ECO','Speedup']):
    put(x,260,t,10,'B','right')
rule(54,268,558)
for i,(name,n,f,e) in enumerate(rows+[('Total',*total)]):
    y=288+i*27
    font='B' if i==6 else 'R'
    put(54,y,name,11,font)
    if i<6:
        for offset,val,color in [(-11,n,(.68,)*3),(-4,e,(.13,)*3)]:
            page.draw_rect((152,y+offset,152+val*.142,y+offset+5),fill=color,color=None)
    else:
        rule(54,y-16,558)
    for x,t in zip([391,449,499,558],[f'{n:,.1f}',f'{f:,.1f}',f'{e:,.1f}',f'{n/e:.2f}×']):
        put(x,y,t,10.5,font,'right')
rule(54,458,558)
put(54,475,'Figure 1.',10.5,'B')
put(100,475,'Native CLP-S (light) and ECO (dark) on 40 queries per system. Fixed batching uses the same',10.5)
put(54,488,'index as ECO. Speedup divides native time by ECO time. Each bar starts at zero and uses the same scale.',10.5)
print(paragraph(54,525,'The test used 1,663,548 Loghub records. Hadoop served only for calibration. Each query selected an event code, a record interval and a minimum message length. Record order supplied a synthetic clock.'))
print(paragraph(54,628,'For each query and method, we took the median of five timed trials after warm-up, then summed the medians. Times include process startup and result parsing. Building the index took another 437 ms across the six systems.'))
print(paragraph(317,525,'ECO ran faster than native CLP-S on 215 of 240 queries. All 6,000 timed runs matched the source counts. For the 144 queries that still needed CLP-S, native execution took 2.480 s and ECO took 1.887 s.'))
print(paragraph(317,628,'Fixed batching was faster on HealthApp and Mac. These results apply to repeated counts on sealed archives with known event codes. They do not establish a speedup for free-text search or for a persistent engine.'))
doc.set_metadata({'title':'ECO: An Event Count Optimizer for Compressed Log Archives'})
doc.subset_fonts()
doc.save('ECO.pdf',garbage=4,deflate=True)
