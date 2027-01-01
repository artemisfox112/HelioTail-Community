const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('assert')
;(async()=>{const b=await chromium.launch({channel:'msedge',args:['--disable-background-networking']});try{
for(let lang of ['ru/','']){
let p=await b.newPage({reducedMotion:'reduce'});await p.route('**/*',r=>{let path=new URL(r.request().url()).pathname;let f='docs'+path;return fs.existsSync(f)&&fs.statSync(f).isFile()?r.fulfill({path:f}):r.abort()})
await p.goto('http://localhost/'+lang+'index.html');await p.locator('#winget summary').click({timeout:4000})
for(let width of [320,360,768,1024,1440]){
await p.setViewportSize({width,height:800});await p.evaluate(()=>document.fonts.ready)
let d=await p.locator('#winget code').evaluate(e=>[e.textContent,e.scrollWidth-e.clientWidth,e.getBoundingClientRect().right<=innerWidth])
assert.deepStrictEqual(d,['winget install --id ArtemisFox.HelioTail --exact --source winget',0,true])}
console.log(lang||'en','OK');await p.close()}
}finally{await b.close()}})()