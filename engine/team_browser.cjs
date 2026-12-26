'use strict';
// Only the pinned controller and compiler run on the host. Project code runs in Edge.
const fs=require('node:fs');
const {files,specs,edge,apps}=JSON.parse(fs.readFileSync(0,'utf8'));
const {chromium}=require('playwright-core');
const origin='https://qa.invalid';
const report={ran:0,skipped:0,errors:0,failures:0,issues:[]};
const types={html:'text/html',css:'text/css',json:'application/json',js:'text/javascript',mjs:'text/javascript'};
const headers={'Content-Security-Policy':"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; object-src 'none'; worker-src 'none'"};

function appScript(entry){
  if(Object.hasOwn(apps,entry)){
    const parts=apps[entry];
    return 'const style=document.createElement("style");style.textContent='+JSON.stringify(parts["app.css"]||"")+';document.head.appendChild(style);\n'+parts["app.js"];
  }
  const ts=require('./node_modules/typescript/lib/typescript.js');
  const modules=new Map();
  for(const name of ['react','react/jsx-runtime','react-dom','react-dom/client','scheduler']){
    const lib=name.split('/')[0];
    const file=name.replace('/','-')+'.production.js';
    modules.set(name,fs.readFileSync(__dirname+'/node_modules/'+lib+'/cjs/'+file,'utf8'));
  }
  for(const [name,text] of Object.entries(files)){
    if(/\.(?:tsx?|jsx?|cjs|mjs)$/.test(name) && !name.endsWith('.d.ts')){
      const result=ts.transpileModule(text,{fileName:name,compilerOptions:{
        module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,
        esModuleInterop:true,jsx:ts.JsxEmit.ReactJSX}});
      modules.set('/'+name,result.outputText);
    }else if(name.endsWith('.css')){
      modules.set('/'+name,'const s=document.createElement("style");s.textContent='+JSON.stringify(text)+';document.head.appendChild(s);');
    }else if(name.endsWith('.json')){
      modules.set('/'+name,'module.exports=JSON.parse('+JSON.stringify(text)+');');
    }
  }
  // Serialize factories for the browser without evaluating them in the controller.
  const table=[...modules].map(([key,body])=>'['+JSON.stringify(key)+',function(module,exports,require){\n'+body+'\n}]');
  return '(()=>{const process={env:{NODE_ENV:"production"}};const modules=new Map(['+table.join(',')+']);'+
    'const entry='+JSON.stringify('/'+entry)+';'+
    'const loaded=new Map();function use(id,from="/"){'+
    'if(id.startsWith("."))id=decodeURIComponent(new URL(id,location.origin+from).pathname);'+
    'const key=["",".tsx",".ts",".jsx",".js",".mjs",".cjs","/index.tsx","/index.ts","/index.js","/index.jsx"].map(x=>id+x).find(x=>modules.has(x));'+
    'if(!key)throw Error("Missing module");if(loaded.has(key))return loaded.get(key).exports;'+
    'const m={exports:{}};loaded.set(key,m);modules.get(key)(m,m.exports,x=>use(x,key));return m.exports;}'+
    'const App=use(entry).default;if(App)use("react-dom/client").createRoot(document.getElementById("root")).render(use("react").createElement(App));})();';
}

async function check(browser,name,spec,width){
  report.ran++;
  const context=await browser.newContext({viewport:{width,height:width===390?844:768},
    serviceWorkers:'block',offline:true,acceptDownloads:false,permissions:[]});
  let step=0;
  let error=false;
  try{
    const react=!spec.entry.endsWith('.html');
    const app=react?appScript(spec.entry):null;
    const url=origin+'/'+(react?'__ht__.html':spec.entry.split('/').map(encodeURIComponent).join('/'));
    await context.routeWebSocket('**/*',ws=>{error=true;return ws.close()});
    await context.route('**/*',async route=>{
      const req=route.request(),u=new URL(req.url());
      const key=decodeURIComponent(u.pathname.slice(1));
      if(u.origin===origin && req.method()==='GET'){
        if(react && key==='__ht__.html')return route.fulfill({headers,contentType:'text/html; charset=utf-8',
          body:'<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><div id="root"></div><script src="/__ht__.js"></script>'});
        if(react && key==='__ht__.js')return route.fulfill({headers,contentType:'text/javascript; charset=utf-8',body:app});
        const ext=key.split('.').pop();
        if(Object.hasOwn(files,key)&&Object.hasOwn(types,ext))
          return route.fulfill({headers,contentType:types[ext]+'; charset=utf-8',body:files[key]});
      }
      error=true;
      return route.abort();
    });
    const page=await context.newPage();
    context.on('page',p=>{error=true;p.close().catch(()=>{})});
    page.on('pageerror',()=>error=true);
    page.on('console',msg=>{if(msg.type()==='error')error=true});
    page.on('dialog',d=>{error=true;d.dismiss().catch(()=>{})});
    page.setDefaultTimeout(2500);
    await page.goto(url);
    for(const [action,selector,value] of spec.steps){
      step++;
      const loc=page.locator('css='+selector);
      if(action==='click')await loc.click();
      if(action==='fill')await loc.fill(value);
      if(action==='visible')await loc.waitFor({state:'visible'});
      if(action==='text'){
        await loc.waitFor({state:'visible'});
        await page.waitForFunction(([s,v])=>document.querySelector(s)?.innerText.trim()===v,[selector,value]);
      }
    }
    await page.waitForTimeout(100);
    if(error || new URL(page.url()).origin!==origin ||
       await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth+1))throw Error();
  }catch{
    report.failures++;
    if(report.issues.length<8)report.issues.push({test:name+':Playwright.width_'+width+'_step_'+step,kind:'AssertionError',line:1});
  }finally{await context.close()}
}

(async()=>{
  // Use an explicit, fresh profile. Some Edge versions reject the default
  // debugging profile during startup. Never retry a scenario or an assertion.
  let profile;
  for(let n=0;n<3;n++){
    const dir=fs.mkdtempSync(__dirname+'/edge-');
    try{
      profile=await chromium.launchPersistentContext(dir,{
        executablePath:edge,headless:true,chromiumSandbox:true,timeout:6000,
        offline:true,serviceWorkers:'block',acceptDownloads:false,permissions:[],
        args:['--disable-background-networking','--disable-extensions','--disable-sync','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND']});
      break;
    }catch(e){
      if(n===2)throw e;
      await new Promise(resolve=>setTimeout(resolve,200*(n+1)));
    }
  }
  const browser=profile.browser();
  try{
    for(const [name,spec] of Object.entries(specs))
      for(const width of [1366,390])await check(browser,name,spec,width);
  }finally{
    // All scenario contexts must finish. Bound only the idle profile shutdown.
    // The parent job closes any remaining descendants after the controller exits.
    await Promise.race([profile.close(),new Promise(resolve=>setTimeout(resolve,2000))]);
  }
  fs.writeSync(1,JSON.stringify(report));
})().then(()=>process.exit(0),()=>process.exit(2));
