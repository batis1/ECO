import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
const root=path.resolve('dist')
const server=http.createServer((req,res)=>{
 let f=path.resolve(root,'.'+new URL(req.url,'http://localhost').pathname)
 if(f===root) f=path.join(root,'index.html')
 if(!f.startsWith(root+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return res.writeHead(404).end()
 res.setHeader('Content-Type',({'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript','.pdf':'application/pdf','.woff2':'font/woff2','.zip':'application/zip'})[path.extname(f)]||'application/octet-stream')
 fs.createReadStream(f).pipe(res)
})
server.listen(Number(process.env.PORT||4173),'127.0.0.1',()=>console.log(server.address()))
