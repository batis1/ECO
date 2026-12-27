import fs from 'node:fs'
import {build} from 'esbuild'
import {parse} from 'csv-parse/sync'
const read=p=>fs.readFileSync('../'+p,'utf8')
const csv=p=>parse(read(p),{columns:true,cast:true,trim:true})
const jsonl=p=>read(p).trim().split('\n').map(l=>JSON.parse(l))
const median=a=>a.sort((a,b)=>a-b)[Math.floor(a.length/2)]
const data={native:csv('native/summary.csv'),lab:[],cli:{}}
for(const [name,folder] of [['balanced','heldout'],['frequent','stress']]){
 data.cli[name]=csv('adaptive/'+folder+'/summary.csv')
 for(const d of data.cli[name]){
  let rows=jsonl('adaptive/'+folder+'/'+d.dataset+'.jsonl').filter(r=>r.rep>=0)
  if(rows.length!==d.queries*25||rows.some(r=>!r.exact))throw Error('Invalid CLI data')
  for(const m of ['adaptive','native','aggregate','prune','single']){
    const by=Object.groupBy(rows.filter(r=>r.method===m),r=>r.qid)
    const sum=Object.values(by).reduce((n,g)=>n+median(g.map(r=>r.us))/1000,0)
    if(Math.abs(sum-d[m])>1e-6)throw Error('Summary mismatch '+m)
  }
 }
}
const openStack=JSON.parse(read('adaptive/heldout/OpenStack.json'))
const traces=jsonl('adaptive/heldout/OpenStack.jsonl').filter(r=>r.rep>=0)
const total=Object.keys(openStack.seal).filter(key=>key.startsWith('shards/')).length
data.replays=['0-wide','1-wide','1-interior','0-narrow'].map(id=>{
 const query=openStack.queries.find(q=>q.id===id)
 const trace=method=>{
  const rows=traces.filter(r=>r.method===method&&r.qid===id)
  if(rows.length!==5||rows.some(r=>!r.exact||['known','residual','plan','value'].some(k=>r[k]!==rows[0][k])))throw Error('Inconsistent trace '+id)
  return rows[0]
 }
 const a=trace('adaptive'),p=trace('prune')
 if(total!==16||a.value!==p.value||a.residual>p.residual||p.residual>total||a.plan==='native')throw Error('Invalid replay '+id)
 return {...query,total,groups:[total-p.residual,p.residual-a.residual,a.residual],known:a.known,value:a.value}
})
const retry=jsonl('layout_study/retry.jsonl')
const trials=jsonl('layout_study/order.jsonl').map(r=>r.pre_resident?retry.find(t=>t.layout===r.layout&&t.mode===r.mode&&t.repeat===r.repeat):r)
for(const r of jsonl('layout_study/diagnostics.jsonl').filter(r=>r.exists)){
 let item={...r}
 for(const mode of ['fused','exists']){
  let a=trials.filter(t=>t.layout===r.layout&&t.mode===mode)
  if(a.length!==3||a.some(t=>t.pre_resident))throw Error('Invalid ordering experiment')
  item[mode]=a.every(t=>t.status==='oom')?null:median(a.map(t=>t.elapsed_ms))/1000
 }
 data.lab.push(item)
}
fs.mkdirSync('dist/assets',{recursive:true})
const copy=(from,to)=>fs.copyFileSync(from,'dist/assets/'+to)
copy('node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2','geist.woff2')
copy('node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2','plex.woff2')
copy('ECO.pdf','ECO.pdf')
for(const p of ['index.html','style.css','favicon.svg'])fs.copyFileSync(p,'dist/'+p)
await build({entryPoints:['app.js'],outfile:'dist/app.js',bundle:true,format:'iife',minify:true,define:{STUDY:JSON.stringify(data)}})
console.log('Validated 6000 timed queries and ordering data. Built site.')
