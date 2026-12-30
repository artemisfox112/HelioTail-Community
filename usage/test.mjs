import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import worker from './worker.mjs';
const db=new DatabaseSync(':memory:');
db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'));
let allowed=true;
const env={BUDGET:{limit:async ({key})=>{assert.equal(key,"usage-v1");return {success:allowed}}},DB:{prepare:q=>({bind:(...args)=>({run:()=>db.prepare(q).run(...args)})})}};
const day=n=>new Date(Date.now()-86400000*n).toISOString().slice(0,10);
let sample={version:'1.0.0-beta.18.1',day:day(0),metric:'day',count:1};
async function submit(x,route='/v1/count'){
 const body=typeof x==='string'?x:JSON.stringify(x);
 const req=new Request("https://test.invalid"+route,{method:"POST",body,headers:{"content-length":String(Buffer.byteLength(body)),"content-type":"application/json","x-test":"PRIVATE","Cookie":"SENSITIVE","cf-connecting-ip":"192.0.2.1"}});
 return (await worker.fetch(req,env)).status;
}
for(const change of [{ip:"192.0.2.1"},{metric:"PRIVATE"},{version:"private"},{day:day(8)},{day:day(-1)},{day:"2026-02-31"},{metric:"commands"},{metric:"errors",day:day(1),count:10001},{count:2},{count:true},{count:1.5},{metric:["teams"]},{id:"secret"},{path:"PRIVATE"}])assert.equal(await submit({...sample,...change}),400);
assert.equal(await submit(sample,'/v1/count?q=PRIVATE'),404);
assert.equal(await submit('{"day":"PRIVATE",'+JSON.stringify(sample).slice(1)),400);
for(let i=0;i<50;i++)assert.equal(await submit(sample),204);
assert.equal(await submit({...sample,metric:"commands",day:day(1),count:22}),204);
allowed=false;
assert.equal(await submit(sample),429);
delete env.BUDGET;
assert.equal(await submit(sample),503);
const rows=db.prepare("select * from totals order by day desc").all();
assert.equal(rows.length,2);assert.equal(rows[0].total,50);assert.equal(rows[1].total,22);
assert.doesNotMatch(JSON.stringify(rows),/PRIVATE|SENSITIVE|192\.0/);
console.log("Aggregate SQL and rejection tests passed");
