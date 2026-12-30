import {createServer} from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,mkdtempSync,rmSync,readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import worker from './worker.mjs';
const dir=mkdtempSync(join(tmpdir(),'ht-aggregate-'));
const file=join(dir,'totals.sqlite');
const db=new DatabaseSync(file);
db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'));
const env={BUDGET:{limit:async()=>({success:true})},DB:{prepare:q=>({bind:(...args)=>({run:()=>db.prepare(q).run(...args)})})}};
const server=createServer(async(req,res)=>{
  const chunks=[];
  for await (const part of req)chunks.push(part);
  const input=new Request('http://127.0.0.1'+req.url,{method:req.method,headers:req.headers,body:Buffer.concat(chunks)});
  const output=await worker.fetch(input,env);
  res.writeHead(output.status,Object.fromEntries(output.headers));res.end();
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
try {
  const url='http://127.0.0.1:'+server.address().port+'/v1/count';
  const day=new Date().toISOString().slice(0,10);
  const row={version:'1.0.0-beta.18.1',day,metric:'day',count:1};
  async function send(change,status,suffix=''){
    const response=await fetch(url+suffix,{method:'POST',headers:{'Content-Type':'application/json','Cookie':'sid=TEST_PRIVATE','CF-Connecting-IP':'192.0.2.88','X-Forwarded-For':'2001:db8::abc','User-Agent':'TEST_PRIVATE'},body:JSON.stringify({...row,...change})});
    assert.equal(response.status,status);
    assert.equal(response.headers.get('set-cookie'),null);
    assert.equal(await response.text(),'');
  }
  await Promise.all(Array.from({length:40},()=>send({},204)));
  for(const key of ['email','ip','user','prompt','path','session','command','machine','token'])await send({[key]:'TEST_PRIVATE@example.invalid'},400);
  await send({},404,'?q=TEST_PRIVATE');
  assert.deepEqual(db.prepare('select * from totals').all().map(r=>({...r})),[{day,version:row.version,metric:'day',total:40}]);
  db.close();
  await send({},503);
  for(const name of readdirSync(dir))assert.doesNotMatch(readFileSync(join(dir,name),'latin1'),/TEST_PRIVATE|192\.0\.2\.88|2001:db8|127\.0\.0\.1|example\.invalid/);
  console.log('HTTP OK: 40 accepted, 10 rejected, 1 storage failure handled, 1 aggregate, no test identifiers in storage');
} finally {server.close();rmSync(dir,{recursive:true,force:true})}
