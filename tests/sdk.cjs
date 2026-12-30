// Independent MCP SDK integration test. No real desktop access or commands.
const {Client}=require("@modelcontextprotocol/sdk/client/index.js");
const {StdioClientTransport}=require("@modelcontextprotocol/sdk/client/stdio.js");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const os=require("node:os");
const version="1.0.0-beta.18.1";
async function run(){
 const root=fs.mkdtempSync(path.join(os.tmpdir(),"community-sdk-"));
 fs.writeFileSync(path.join(root,"test.txt"),"Hello Привет");
 try {
  for(const [profile,count,compact] of [["read",27],["read",13,true],["edit",38],["develop",55],["desktop",6],["full",61]]){
   const t=new StdioClientTransport({command:process.env.LC_PYTHON||"py",
    args:[...(process.env.LC_PYTHON?[]:["-3.13"]),"-I","-B",path.resolve(__dirname,"../community.py"),"--root",root,"--profile",profile,
     ...(compact?["--compact-catalog"]:[])],
    env:{...process.env}});
   const c=new Client({name:"community-test",version:"1.0.0"});
   try {
    await c.connect(t);
    assert.equal(c.getServerVersion().version,version);
    const list=await c.listTools();
    assert.equal(list.tools.length,count);
    if(profile==="read"){
     const read=file=>c.callTool(compact?{name:"read_text",arguments:{page:{path:file}}}:{name:"read_file",arguments:{path:file}});
     assert.equal(list.tools.some(t=>t.name==="read_file"),!compact);
     const r=await read("test.txt");
     assert.equal(JSON.parse(r.content[0].text).text,"Hello Привет");
     const bad=await read("../outside");
     assert.equal(bad.isError,true);
    }
    console.log("PASS",profile,compact?"compact":"standard",count);
   }finally{await c.close();}
  }
  const sub=path.join(root,"Demo");
  fs.mkdirSync(sub);
  fs.writeFileSync(path.join(sub,"inside.txt"),"scoped");
  try {
   const transport=new StdioClientTransport({command:process.env.LC_PYTHON||"py",
    args:[...(process.env.LC_PYTHON?[]:["-3.13"]),"-I","-B",path.resolve(__dirname,"../community.py"),"--root",root,"--profile","read","--all-projects"],
    env:{...process.env}});
   const group=new Client({name:"community-group-test",version:"1.0.0"});
   try {
    await group.connect(transport);
    assert.equal((await group.listTools()).tools.length,29);
    const listed=await group.callTool({name:"project_find",arguments:{query:"demo"}});
    assert.deepEqual(JSON.parse(listed.content[0].text).projects,["Demo"]);
    const good=await group.callTool({name:"read_file",arguments:{project:"Demo",path:"inside.txt"}});
    assert.equal(JSON.parse(good.content[0].text).text,"scoped");
    const bad=await group.callTool({name:"read_file",arguments:{project:"..",path:"test.txt"}});
    assert.equal(bad.isError,true);
    console.log("PASS group routing");
   }finally{await group.close();}
  }finally{fs.unlinkSync(path.join(sub,"inside.txt"));fs.rmdirSync(sub);}
 }finally{fs.unlinkSync(path.join(root,"test.txt"));fs.rmdirSync(root);}
}
run().catch(e=>{console.error(e.message);process.exitCode=1;});
