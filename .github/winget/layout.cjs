const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
const cmd='winget install --id ArtemisFox.HelioTail --exact --source winget'
const accepted=process.argv.includes('--accepted')
;(async()=>{
 const b=await chromium.launch({channel:'msedge',args:['--disable-background-networking']})
 try {
 for(const lang of ['ru/','']) for(const mobile of [true,false]){
  const p=await b.newPage({isMobile:mobile,hasTouch:mobile,reducedMotion:'reduce'})
  await p.route('**/*',r=>{
    const f='docs'+new URL(r.request().url()).pathname
    return fs.existsSync(f)&&fs.statSync(f).isFile()?r.fulfill({path:f}):r.abort()
  })
  await p.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.copied=t}}}))
  await p.goto('http://localhost/'+lang+'index.html')
  const box=p.locator('.wg')
  assert.equal(await box.getAttribute('data-state'),accepted?'accepted':'indexed')
  assert.equal(await box.locator('a').getAttribute('href'),'https://github.com/microsoft/winget-pkgs/pull/519157')
  if(!accepted)await p.locator('#winget summary').click({timeout:4000})
  for(const width of mobile?[320,360,375,390,430,560,768]:[811,970,1024,1280,1440,1920]){
   await p.setViewportSize({width,height:900})
   await p.evaluate(()=>document.fonts.ready)
   const result=await box.evaluate(el=>{
     const r=el.getBoundingClientRect()
     const rect=s=>document.querySelector(s).getBoundingClientRect()
     return [r.left>=0,r.right<=innerWidth+1,r.top>=rect('.note').bottom,r.bottom<=rect('.trust').top,document.documentElement.scrollWidth<=innerWidth+1,
       [el,...el.querySelectorAll('*')].every(x=>x.scrollWidth<=x.clientWidth+1)]
   })
   assert(result.every(Boolean),lang+' '+width+' '+result)
   if(!accepted){
    const d=await p.locator('#winget code').evaluate(e=>[e.textContent,e.scrollWidth-e.clientWidth,e.getBoundingClientRect().right<=innerWidth])
    assert.deepEqual(d,[cmd,0,true])
   }
   if(process.env.WG_SHOTS && [390,1440].includes(width)){
    await p.evaluate(()=>scrollTo(0,0))
    await p.screenshot({path:process.env.WG_SHOTS+'/'+(lang?'ru':'en')+width+accepted+'.jpg',quality:75})
   }
  }
  if(!accepted){
    const button=box.locator('button')
    const press=()=>mobile?button.tap():button.click()
    await press()
    await p.waitForFunction(()=>window.copied)
    assert.equal(await p.evaluate(()=>window.copied),cmd)
    await p.evaluate(()=>navigator.clipboard.writeText=async()=>{throw Error()})
    await press()
    await p.waitForFunction(()=>getSelection().toString().length>0)
    assert.equal(await p.evaluate(()=>getSelection().toString()),cmd)
  }
  console.log(lang||'en',mobile?'mobile':'desktop','OK')
  await p.close()
 }
 }finally{await b.close()}
})()
