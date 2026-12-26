'use strict';
// This process runs inside the disposable AppContainer, without user config or plugins.
const fs=require('node:fs');
const path=require('node:path');
process.env.TMP=process.env.TEMP=process.env.HT_TEST_TEMP;
process.env.NODE_ENV='production';
async function bundle(){
  const {build}=await import('vite');
  const output=await build({
    configFile:false,envDir:false,publicDir:false,root:process.cwd(),logLevel:'silent',
    cacheDir:process.env.TEMP,css:{postcss:{plugins:[]}},oxc:{jsx:{runtime:'automatic'}},
    define:{'process.env.NODE_ENV':'"production"'},
    build:{write:false,minify:false,cssCodeSplit:false,reportCompressedSize:false,
      lib:{entry:path.resolve('__ht_mount__.tsx'),name:'HelioTailDemo',formats:['iife']}}
  });
  const result=Array.isArray(output)?output[0]:output;
  const scripts=result.output.filter(o=>o.type==='chunk');
  if(scripts.length!==1)throw Error('Unsupported chunks');
  fs.writeFileSync(path.join(process.env.TEMP,'app.js'),scripts[0].code);
  const css=result.output.filter(o=>o.fileName.endsWith('.css')).map(o=>o.source).join('\n');
  if(css)fs.writeFileSync(path.join(process.env.TEMP,'app.css'),css);
}
bundle().then(()=>{fs.writeSync(1,'ok');process.exit(0)},()=>{fs.writeSync(1,'error');process.exit(0)});
