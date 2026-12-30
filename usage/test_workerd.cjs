const {Miniflare,Log,LogLevel}=require("miniflare");
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=__dirname;
const dbdir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'ht-db-'));
(async()=>{
const mf=new Miniflare({modules:true,ratelimits:{BUDGET:{namespace_id:"181007",simple:{limit:120,period:60}}},scriptPath:path.join(root,'worker.mjs'),modulesRoot:root,compatibilityDate:'2026-01-01',d1Databases:{DB:'ht181'},d1Persist:dbdir,host:'127.0.0.1',port:0,log:new Log(LogLevel.ERROR),cf:false});
try{
const db=await mf.getD1Database('DB');
await db.exec(fs.readFileSync(path.join(root,'schema.sql'),'utf8').replace(/\s+/g,' '));
const day=new Date().toISOString().slice(0,10);
const row={version:'1.0.0-beta.18.1',day,metric:'day',count:1};
for(let i=0;i<10;i++){
 const r=await fetch(new URL('/v1/count',await mf.ready),{method:'POST',headers:{'Content-Type':'application/json','cookie':'id=PRIVATE_CHECK','x-forwarded-for':'192.0.2.78'},body:JSON.stringify(i===9?{...row,email:'PRIVATE_CHECK'}:row)});
 assert.equal(r.status,i===9?400:204);
}
const rows=await db.prepare("SELECT * FROM totals").all();
assert.deepEqual(rows.results,[{version:row.version,day,metric:'day',total:9}]);
console.log("D1 emulator verified",rows.results)
}finally{await mf.dispose()}
for(const f of fs.readdirSync(dbdir,{recursive:true})){
const file=path.join(dbdir,f);
if(fs.statSync(file).isFile())assert.doesNotMatch(fs.readFileSync(file,'latin1'),/PRIVATE_CHECK|192\.0\.2\.78|127\.0\.0\.1/)}
fs.rmSync(dbdir,{recursive:true,force:true});
console.log("Storage scan OK")
})().catch(e=>{console.error(e.message.slice(0,320));process.exitCode=1})