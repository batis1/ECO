import {createIcons,CodeXml,Download,Menu,ArrowDown,FileText,ArrowUpRight,ChartNoAxesCombined,ArrowRight,Plus,ArrowUp,ChevronDown} from 'lucide'
import {scene} from './scene'
const paint=()=>createIcons({icons:{CodeXml,Download,Menu,ArrowDown,FileText,ArrowUpRight,ChartNoAxesCombined,ArrowRight,Plus,ArrowUp,ChevronDown}})
const icon=n=>'<i data-lucide="'+n+'"></i>'
const el=id=>document.getElementById(id)
const fmt=(v,d=0)=>v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d})
const sum=(rows,k)=>rows.reduce((s,r)=>s+r[k],0)
const {cli,native,lab}=STUDY
cli.all=cli.balanced.map(a=>{
 const b=cli.frequent.find(r=>r.dataset===a.dataset),row={...a}
 for(const k of ['queries','native','single','prune','aggregate','adaptive','wins','no_clp'])row[k]+=b[k]
 return row
})
const q=sum(cli.all,'queries')
const ordered=lab.find(r=>r.layout==='native16')
const ratio=sum(cli.all,'native')/sum(cli.all,'adaptive')
el('metrics').innerHTML=[
 [fmt(100*(1-1/ratio),1)+'<em>%</em>','Less query time',fmt(ratio,2)+'× as fast as native CLP-S over '+q+' queries, excluding index setup'],
 [fmt(ordered.fused/ordered.exists,1)+'<em>×</em>','Peak speedup','CLP-S lab test: field check on ordered 16 MiB archives'],
 [fmt(100*sum(cli.all,'no_clp')/q)+'<em>%</em>','Queries without scans',sum(cli.all,'no_clp')+' of '+q+' benchmark queries never ran CLP-S'],
 [fmt(100*ordered.schema_skips/ordered.archives,1)+'<em>%</em>','Archives skipped (peak)',ordered.schema_skips+' of '+ordered.archives+' archives in the same lab test']
].map(([v,t,n])=>'<div><strong>'+v+'</strong><p><b>'+t+'</b>'+n+'</p></div>').join('')
function menu(open){
 el('nav').classList.toggle('open',open)
 el('menu').setAttribute('aria-expanded',open)
}
el('menu').onclick=()=>menu(!el('nav').classList.contains('open'))
document.addEventListener('click',e=>{if(!el('menu').contains(e.target))menu(false)})
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu(false)})
const links=[...document.querySelectorAll('nav a')]
function scrollSpy(){
 let current=links.filter(a=>document.querySelector(a.hash).getBoundingClientRect().top<120).at(-1)
 if(innerHeight+scrollY>=document.documentElement.scrollHeight-2)current=links.at(-1)
 links.forEach(a=>a.classList.toggle('active',a===current))
}
addEventListener('scroll',scrollSpy)
scrollSpy()
const baselines={cli:{native:'Native CLP-S',aggregate:'Fixed aggregate',prune:'Pruning',single:'Single archive'},native:{S:'Fixed two-level',B:'Fixed block',P:'Packed scan',C:'Tile scan'}}
const groups={all:'Both workloads',balanced:'Balanced',frequent:'Frequency-weighted'}
let study='cli',group='all',base='native'
function select(id,title,options,current){
 return '<label><select id="'+id+'" aria-label="'+title+'">'+Object.entries(options).map(([k,v])=>'<option value="'+k+'" '+(current===k?'selected':'')+'>'+v+'</option>').join('')+'</select>'+icon('chevron-down')+'</label>'
}
function mark(id,value){
 for(const b of el(id).children)b.setAttribute('aria-pressed',b.dataset.id===value)
}
function controls(){
 mark('study',study)
 el('filters').innerHTML=(study==='cli'?select('group','Workload',groups,group):'')+select('base','Baseline',baselines[study],base)
 el('base').onchange=e=>{base=e.target.value;render()}
 if(el('group'))el('group').onchange=e=>{group=e.target.value;render()}
 render()
}
for(const b of el('study').children)b.onclick=()=>{
 if(study===b.dataset.id)return
 study=b.dataset.id;base=study==='cli'?'native':'S';controls()
}
function render(){
 const cpp=study==='native',rows=cpp?native:cli[group],unit=cpp?'µs':'ms',scale=cpp?1000:1,k=cpp?'T':'adaptive'
 const label=baselines[study][base],max=Math.max(...rows.flatMap(r=>[r[base],r[k]]))
 const before=sum(rows,base),after=sum(rows,k),gain=(a,b)=>fmt(100*(1-b/a),1)+'%'
 el('description').innerHTML=cpp?'144 queries per system across <strong>'+fmt(sum(rows,'rows'))+' records</strong>.':'ECO was faster than native CLP-S on <strong>'+sum(rows,'wins')+' of '+sum(rows,'queries')+' queries</strong> across six systems.'
 el('legend').innerHTML='<span><b class="key"></b>'+label+'</span><span><b class="key eco"></b>ECO</span>'
 el('units').textContent='Query time ('+unit+') · Lower is better · Excludes '+(cpp?'loading and index setup':'index setup')
 const bar=v=>'<span class="bar"><b style="width:calc((100% - 78px) * '+v/max+')"></b>'+fmt(v*scale,cpp?2:1)+'</span>'
 const name=r=>r.data||r.dataset.replace('Zookeeper','ZooKeeper')
 el('chart').innerHTML=rows.map(r=>{
  const ratio=r[base]/r[k],tie=Math.abs(ratio-1)<.001,score=tie?'≈1.00×':ratio.toFixed(2)+'×'+(ratio<1?'<small>slower</small>':'')
  const detail=cpp?fmt(r.setup_s,2)+' s setup · '+fmt(r.arrays_mib,1)+' MiB across experimental arrays · '+r.short_circuits+' short circuits':r.wins+' of '+r.queries+' faster than native CLP-S · '+r.no_clp+' without a CLP invocation · '+fmt(r.index_ms,1)+' ms index build'
  return '<div class="record"><button class="row" aria-expanded="false"><span class="name">'+name(r)+'</span><span class="bars">'+bar(r[base])+bar(r[k])+'</span><span class="ratio'+(tie?'':ratio>1?' win':' loss')+'">'+score+'</span>'+icon('plus')+'</button><div class="breakdown" hidden>'+fmt(r.rows)+' records · '+detail+'</div></div>'
 }).join('')
 for(const b of document.querySelectorAll('.row'))b.onclick=()=>{
  b.nextElementSibling.hidden=!b.nextElementSibling.hidden
  b.setAttribute('aria-expanded',!b.nextElementSibling.hidden)
 }
 const change=fmt(Math.abs(1-after/before)*100,1)+'% '+(after<before?'less':'more')+' time'
 el('totals').innerHTML='<strong>Total query time</strong><span>'+fmt(before*scale,2)+' → '+fmt(after*scale,2)+' '+unit+'</span><b class="'+(after<before?'win':'loss')+'">'+change+'</b>'
 el('insight').textContent=cpp
  ? 'The test used decoded columns. The two-level strategy was faster than ECO on BGL and Spark. On Thunderbird they differed by only 0.002 µs.'
  : 'All '+fmt(sum(rows,'queries')*25)+' timed runs returned exact counts. The index alone answered '+sum(rows,'no_clp')+' queries. Routing reduced total time by '+gain(sum(rows,'aggregate'),after)+' compared with fixed aggregation using the same index.'
 el('export').onclick=()=>{
  const csv=[['system','records','workload','baseline','baseline_'+(cpp?'us':'ms'),'eco_'+(cpp?'us':'ms'),'speedup'],...rows.map(r=>[name(r),r.rows,cpp?'144 queries':groups[group],label,(r[base]*scale).toFixed(6),(r[k]*scale).toFixed(6),r[base]/r[k]])]
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([csv.map(r=>r.join(',')).join('\r\n')],{type:'text/csv'}))
  a.download='eco-'+study+'-'+(cpp?'':group+'-')+base+'.csv';a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),2000)
 }
 paint()
}
const layouts={
 native16:['Ordered 16 MiB','The field appears in only four archives. Adding a field check lets CLP-S skip the rest.'],
 mixed16:['Mixed 16 MiB','Mixing records spreads the field across every archive. The same check now eliminates no scans.'],
 native64:['Ordered 64 MiB','The field check still rules out 15 archives, but both batches ran out of memory.'],
 group64:['Grouped 64 MiB','Grouping records isolates the field in four archives. Only the query with the field check finished within the memory limit.']
}
el('layouts').innerHTML=Object.entries(layouts).map(([k,[title]])=>'<button data-id="'+k+'">'+title+'</button>').join('')
const slowest=Math.max(...lab.flatMap(r=>[r.fused,r.exists]))
function probe(id){
 const r=lab.find(d=>d.layout===id)
 mark('layouts',id)
 el('probe').textContent=r.archives+' ARCHIVES · '+r.matches+' MATCHES'
 el('blocks').innerHTML=Array.from({length:r.archives},(_,i)=>'<b class="'+(i<r.schema_skips?'':'scanned')+'" style="--delay:'+(i%12)*240+'ms"></b>').join('')+icon('arrow-right')
 el('skips').innerHTML='<span>'+r.schema_skips+' / '+r.archives+'</span> archives skipped'
 el('reason').textContent=layouts[id][1]+(r.fused&&r.exists?' The batch ran '+fmt(r.fused/r.exists,2)+'× as fast with the field check.':'')
 el('labtimes').innerHTML=[['Original batch',r.fused],['With field check',r.exists]].map(([t,v])=>'<div class="'+(v===null?'oom':'')+'"><span>'+t+'</span><span>'+(v===null?'Out of memory':fmt(v,3)+' s')+'</span><i><b style="width:'+(v===null?100:100*v/slowest)+'%"></b></i></div>').join('')
 paint()
}
for(const b of el('layouts').children)b.onclick=()=>probe(b.dataset.id)
probe('native16')
controls()
scene(STUDY.replays)

// A small repeating grain keeps the glass visible against the pale background.
const paper=document.createElement('canvas')
paper.width=paper.height=128
const ctx=paper.getContext('2d'),grain=ctx.createImageData(128,128)
for(let i=0;i<grain.data.length;i+=4){
 const shade=Math.random()<.5?0:255
 grain.data.fill(shade,i,i+3)
 grain.data[i+3]=Math.random()*7
}
ctx.putImageData(grain,0,0)
document.documentElement.style.setProperty('--paper','url('+paper.toDataURL()+')')

const pointer=document.createElement('div')
pointer.id='pointer'
pointer.setAttribute('aria-hidden','true')
const tip=pointer.appendChild(document.createElement('span'))
document.body.append(pointer)
const root=document.documentElement
const hidePointer=()=>root.classList.remove('tracking')
document.addEventListener('pointermove',e=>{
 if(e.pointerType!=='mouse'||e.clientX>=root.clientWidth)return hidePointer()
 const target=e.target.closest('a,button,select,summary')
 let hint=''
 if(target?.matches('.row,summary')){
  const open=target.matches('summary')?target.parentElement.open:target.getAttribute('aria-expanded')==='true'
  hint=open?'Hide details':'View details'
 }else if(target?.matches('[download],#export'))hint='Download'
 else if(target?.matches('[target="_blank"]'))hint=target.classList.contains('source')?'Open GitHub':'Open PDF'
 else if(target?.matches('select'))hint=target.getAttribute('aria-label')
 if(tip.textContent!==hint)tip.textContent=hint
 pointer.classList.toggle('over',!!target)
 pointer.classList.toggle('flip',e.clientX>innerWidth-155)
 pointer.classList.toggle('above',e.clientY>innerHeight-55)
 pointer.style.transform='translate3d('+e.clientX+'px,'+e.clientY+'px,0)'
 root.classList.add('tracking')
})
root.addEventListener('pointerleave',hidePointer)
window.addEventListener('blur',hidePointer)
document.addEventListener('keydown',hidePointer)
document.addEventListener('click',hidePointer)
document.addEventListener('scroll',hidePointer)
