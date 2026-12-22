// Copia la web de Trace Map (la carpeta de arriba) a www/, que es lo que va dentro de la app
const fs=require('fs'),path=require('path');
const src=path.join(__dirname,'..'),dst=path.join(__dirname,'www');
const SKIP=new Set(['app','.git','.github','README.md','.nojekyll','sw.js','web','config.example.js']);
fs.rmSync(dst,{recursive:true,force:true});fs.mkdirSync(dst);
for(const n of fs.readdirSync(src)){if(SKIP.has(n)||n.startsWith('.'))continue;fs.cpSync(path.join(src,n),path.join(dst,n),{recursive:true})}
console.log('www listo');
