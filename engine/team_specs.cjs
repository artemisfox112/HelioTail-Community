'use strict';
// A separate, explicitly owner-trusted Playwright Test mode. No app script runs
// in the controller. Only the exact test files approved by the owner enter Node.
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const {spawn}=require('node:child_process');
const {files,specs,edge}=JSON.parse(fs.readFileSync(0,'utf8'));
const names=Object.keys(specs);
const suite=path.join(__dirname,'suite');
const types={html:'text/html',css:'text/css',js:'text/javascript',mjs:'text/javascript',json:'application/json'};
const server=http.createServer((req,res)=>{
  let key;
  try{key=decodeURIComponent(new URL(req.url,'http://localhost').pathname.slice(1))||'index.html'}
  catch{res.writeHead(400).end();return}
  if(req.headers.host!==address || !['GET','HEAD'].includes(req.method) ||
     !Object.hasOwn(files,key) || !Object.hasOwn(types,key.split('.').pop())){
    res.writeHead(404).end();return;
  }
  res.writeHead(200,{'Content-Type':types[key.split('.').pop()]+'; charset=utf-8',
    'Cache-Control':'no-store','Cross-Origin-Resource-Policy':'same-origin',
    'Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"});
  res.end(files[key]);
});
let address;
async function suiteRun(browser){
  const endpoint=new URL(browser.wsEndpoint());
  if(endpoint.protocol!=='ws:' || endpoint.hostname!=='127.0.0.1' || endpoint.pathname.length<24)throw Error();
  for(const name of names){
    const file=path.resolve(suite,name);
    if(!file.startsWith(suite+path.sep)||name.includes('\\')||name.includes(':')||
       name.split('/').some(s=>!s||s==='..'||s==='.'||s.toLowerCase()==='node_modules')||
       !/\.(?:[cm]?[jt]s|jsx|tsx)$/.test(name))throw Error();
    fs.mkdirSync(path.dirname(file),{recursive:true});
    fs.writeFileSync(file,specs[name],{flag:'wx'});
  }
  await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok));
  address='127.0.0.1:'+server.address().port;
  const config={
    testDir:'./suite', workers:1, forbidOnly:true, retries:0,
    timeout:12000,globalTimeout:50000,outputDir:'./out',reporter:[['json',{outputFile:'./results.json'}]],
    use:{browserName:'chromium',headless:true,baseURL:'http://'+address,
      connectOptions:{wsEndpoint:endpoint.href,timeout:8000},
      launchOptions:{executablePath:edge,chromiumSandbox:true},
      trace:'off',screenshot:'off',video:'off',serviceWorkers:'block'},
    projects:[{name:'desktop',use:{viewport:{width:1366,height:768}}},
              {name:'mobile',use:{viewport:{width:390,height:844},isMobile:true,hasTouch:true}}]
  };
  fs.writeFileSync('config.cjs','module.exports='+JSON.stringify(config)+';module.exports.testMatch=/./;');
  const cli=path.join(path.dirname(require.resolve('playwright/package.json')),'cli.js');
  const code=await new Promise((ok,fail)=>{
    spawn(process.execPath,[cli,'test','--config=config.cjs'],{windowsHide:true,stdio:'ignore'})
      .once('error',fail).once('exit',ok);
  });
  const result={ran:0,skipped:0,failures:0,errors:0,issues:[]};
  const missing=new Set(names.flatMap(n=>['desktop','mobile'].map(p=>p+':'+n)));
  function fail(name,project,line,kind){
    result.failures++;
    if(result.issues.length<8)result.issues.push({test:name+':Playwright.'+project,kind,
      line:Number.isInteger(line)&&line>0&&line<=50000?line:1});
  }
  function visit(s){
    for(const spec of s.specs||[]){
      const file=spec.file.replaceAll('\\','/');
      if(!Object.hasOwn(specs,file))throw Error('Unknown file');
      for(const test of spec.tests){
        const p=test.projectName;
        if(!['desktop','mobile'].includes(p))throw Error('Unknown project');
        result.ran++;
        const last=test.results.at(-1);
        // Browser startup failed before any page assertion. Stop the job
        // instead of asking the writers to change a working application.
        if(last?.status!=='passed' && /browserType[.](?:connect|launch|launchPersistentContext):/.test(last?.error?.message||''))
          throw Error('Browser launch failed');
        if(test.status==='skipped'){result.skipped++;continue}
        missing.delete(p+':'+file);
        if(test.status!=='expected'||last?.status!=='passed'||test.expectedStatus!=='passed')
          fail(file,p,spec.line,'AssertionError');
      }
    }
    for(const child of s.suites||[])visit(child);
  }
  if(![0,1].includes(code)||!fs.existsSync('results.json')||fs.statSync('results.json').size>8*1024*1024)throw Error();
  const data=JSON.parse(fs.readFileSync('results.json','utf8'));
  visit(data);
  for(const item of missing){
    const [p,file]=item.split(':');
    fail(file,p,1,'IncompleteSuite');
  }
  if(data.errors?.length||code!==0&&!result.failures)fail(names[0],'runner',1,'Error');
  return result;
}

async function main(){
  // Launch one disposable browser before Playwright Test can even load spec
  // modules. Each test still runs in its own context. Keep the unguessable
  // Playwright endpoint private to this local suite and never return it.
  const {chromium}=require('playwright-core');
  if(!fs.statSync(edge).isFile())throw Error();
  let browser;
  try{
    browser=await chromium.launchServer({host:'127.0.0.1',port:0,
      executablePath:edge,chromiumSandbox:true,headless:true,timeout:8000,
      args:['--disable-background-networking','--disable-sync','--disable-extensions','--disable-component-update']});
  }catch{process.exit(73)}
  // The host never retries after this point, even when the browser crashes.
  const lost=()=>process.exit(74);
  browser.once('close',lost);
  let result;
  try{
    result=await suiteRun(browser);
  }finally{
    browser.off('close',lost);
    server.close();
    await Promise.race([browser.close(),new Promise(resolve=>setTimeout(resolve,2000))]);
  }
  fs.writeSync(1,JSON.stringify(result));
}
main().then(()=>process.exit(0),()=>process.exit(2));
