'use strict';
// Trusted compiler in a read-only AppContainer. Do not load tsconfig, plugins or user scripts.
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const inputs = JSON.parse(fs.readFileSync(path.join(__dirname, 'types.json'), 'utf8'));
const root = process.cwd();
const names = inputs.map(f => path.resolve(root, f));
const options = {
  noEmit:true, strict:true, skipLibCheck:true, allowJs:true, checkJs:false,
  target:ts.ScriptTarget.ES2022, module:ts.ModuleKind.ESNext,
  moduleResolution:ts.ModuleResolutionKind.Bundler, types:[],
  jsx:ts.JsxEmit.ReactJSX, allowImportingTsExtensions:true, resolveJsonModule:true,
  allowSyntheticDefaultImports:true, esModuleInterop:true,
};
const host=ts.createCompilerHost(options);
host.realpath = p => path.resolve(p);
const program=ts.createProgram(names, options, host);
const errors=ts.getPreEmitDiagnostics(program).filter(d=>d.category===ts.DiagnosticCategory.Error);
const issues=errors.slice(0,8).map(d=>{
  const idx=d.file ? names.indexOf(path.resolve(d.file.fileName)) : -1;
  const line=idx<0 ? 1 : d.file.getLineAndCharacterOfPosition(d.start||0).line+1;
  return {test:inputs[Math.max(0,idx)]+':TypeScript.TS'+d.code,kind:'TypeError',line:Math.min(line,50000)};
});
fs.writeSync(1,JSON.stringify({ran:names.length,skipped:0,failures:0,errors:errors.length,issues}));
