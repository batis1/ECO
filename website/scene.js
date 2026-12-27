const get=id=>document.getElementById(id)
const fmt=n=>n.toLocaleString('en-US')
const colors=['#657887','#277666','#31517e']
const names=['ruled out','via index','via CLP-S']
const clamp=v=>Math.max(0,Math.min(1,v))
export function scene(queries){
 const svg=get('flow'),select=get('query')
 let playing=!matchMedia('(prefers-reduced-motion: reduce)').matches,visible=false
 let t=playing?0:1,last=0,frame,q,files,branches,results,phase
 const text=(x,y,size,label,style='')=>'<text x="'+x+'" y="'+y+'" font-size="'+size+'" '+style+'>'+label+'</text>'
 select.innerHTML=queries.map(r=>'<option>'+r.event+' · '+r.id.split('-')[1]+'</option>').join('')
 function load(){
  q=queries[select.selectedIndex]
  get('predicate').textContent='Rows '+fmt(q.lo)+'–'+fmt(q.hi)+'  ·  Size ≥ '+q.min_size+' B'
  let shapes='',i=0
  const values=[0,q.known,q.value-q.known]
  q.groups.forEach((n,g)=>{
   const center=90+180*g,c=colors[g]
   for(let j=0;j<n;j++,i++){
    const x=22.5+33*i
    const path='M'+x+' 48 C'+x+' 90 '+center+' 67 '+center+' 108'
    shapes+='<g class="file" color="'+c+'"><path class="wire" d="'+path+'"/><path class="pulse" pathLength="1" d="'+path+'"/><g class="sheet" transform="translate('+(x-12)+' 8)"><rect width="24" height="39" rx="3" fill="currentColor" fill-opacity=".16" stroke="currentColor"/><path d="M5 9h14M5 15h10M5 21h14M5 27h8" stroke="currentColor" stroke-width="2"/></g></g>'
   }
   const route='M'+center+' 178 C'+center+' 215 270 196 270 228'
   shapes+='<g class="branch" color="'+c+'"><circle cx="'+center+'" cy="108" r="3" fill="currentColor"/>'+text(center,134,19,n+' '+names[g],'fill="currentColor" font-weight="550"')+text(center,162,19,'+'+fmt(values[g]),'class="amount"')+(g&&n?'<path class="wire" d="'+route+'"/><path class="merge pulse" pathLength="1" d="'+route+'"/>':'')+'</g>'
  })
  svg.innerHTML=shapes+'<g id="answer">'+text(270,264,30,fmt(q.value)+' matches','font-weight="600"')+'</g>'
  svg.setAttribute('aria-label',q.total+' archives grouped by decision. '+q.groups.map((n,i)=>n+' '+names[i]).join(', ')+'. '+fmt(q.value)+' matches.')
  files=[...svg.querySelectorAll('.file')].map(f=>[f.querySelector('.sheet'),f.querySelector('.pulse')])
  branches=[...svg.querySelectorAll('.branch')];results=get('answer');phase=-1
  render()
 }
 function render(){
  const stage=t<.24?0:t<.46?1:t<.71?2:3
  if(stage!==phase){
   phase=stage
   const n=q.groups[2]
   get('phase').textContent=['Check all 16 archive summaries','Count '+fmt(q.known)+' matches from the index',n?'CLP-S scans '+n+' archive'+(n===1?'':'s'):'No CLP-S scan needed',fmt(q.known)+' + '+fmt(q.value-q.known)+' = '+fmt(q.value)+' exact matches'][stage]
  }
  files.forEach(([sheet,pulse],i)=>{
   const p=clamp((t-i*.011)/.1)
   sheet.style.color=p>0?'inherit':'#848d99'
   sheet.style.opacity=.56+.44*p
   pulse.style.strokeDashoffset=1-p
  })
  branches.forEach((b,g)=>{
   const p=clamp((t-[.14,.27,.5][g])/.13)
   b.style.opacity=.62+.38*p
   b.querySelector('.amount').style.opacity=p
   const line=b.querySelector('.merge')
   if(line)line.style.strokeDashoffset=1-clamp((t-(g===1 ? .39 : .58))/.15)
  })
  results.style.opacity=clamp((t-.69)/.07)
 }
 function tick(now){
  if(last)t+=Math.min(100,now-last)/8400
  last=now
  if(t>=1)t=0
  render();frame=requestAnimationFrame(tick)
 }
 function sync(){
  cancelAnimationFrame(frame);last=0
  if(visible&&playing)frame=requestAnimationFrame(tick)
 }
 select.onchange=()=>{t=playing?0:1;load()}
 new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(get('scene'))
 load();sync()
}
