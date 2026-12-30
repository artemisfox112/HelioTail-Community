// No request logging, IP extraction, tracking cookies or public raw reads.
const flags = new Set("first day week month d7 d30 teams connect codex gemini claude_code claude_desktop".split(" "));
const upsert = "INSERT INTO totals(day,version,metric,total) VALUES(?,?,?,?) ON CONFLICT(day,version,metric) DO UPDATE SET total=total+excluded.total";
const reply = status => new Response(null,{status,headers:{"Cache-Control":"no-store"}});
function valid(x,now=Date.now()){
  if(!x || Object.keys(x).sort().join()!=="count,day,metric,version" ||
    x.version!=="1.0.0-beta.18.1" || typeof x.day!=="string" ||
    !/^\d{4}-\d{2}-\d{2}$/.test(x.day) || !Number.isInteger(x.count))return false;
  const stamp=Date.parse(x.day+"T00:00:00Z");
  const age=Math.floor((now-stamp)/86400000);
  if(!Number.isFinite(stamp)||new Date(stamp).toISOString().slice(0,10)!==x.day||age<0||age>7)return false;
  return flags.has(x.metric) ? x.count===1 :
    (x.metric==="commands"||x.metric==="errors")&&age>0&&x.count>0&&x.count<=10000;
}
export default {
  async fetch(req,env){
    const u=new URL(req.url);
    if(u.pathname!=="/v1/count"||u.search||req.method!=="POST")return reply(404);
    const size=Number(req.headers.get("content-length"));
    if(!size||size>160||req.headers.get("content-type")!=="application/json")return reply(400);
    let x;
    try{
      const data=await req.text();
      x=JSON.parse(data);
      if(!valid(x)||JSON.stringify(x)!==data)return reply(400);
    }catch{return reply(400)}
    try{
      // Fixed bucket per Cloudflare location, never keyed on client IP.
      if (!(await env.BUDGET.limit({key:"usage-v1"})).success) return reply(429);
      await env.DB.prepare(upsert).bind(x.day,x.version,x.metric,x.count).run();
      return reply(204);
    }catch{return reply(503)}
  }
};
