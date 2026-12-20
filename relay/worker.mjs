import { DurableObject } from "cloudflare:workers";

// No storage of application frames. A random room ID is independent of the inner TLS secret.
export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const v2 = /^\/v2\/(host|join)\/([a-f0-9]{32})$/.exec(url.pathname);
    if (v2 && req.method==="POST" && !req.headers.has("Origin") && !url.search) {
      const bytes=Number(req.headers.get("content-length") || "0");
      if (!Number.isSafeInteger(bytes) || bytes<0 || bytes>262144) return new Response(null,{status:413});
      return env.ROOMS.get(env.ROOMS.idFromName("v2-"+v2[2])).fetch(req);
    }
    const match = /^\/v1\/(host|join)\/([a-f0-9]{32})$/.exec(url.pathname);
    if (!match || url.search || req.method !== "GET" || req.headers.has("Origin") ||
        req.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return new Response("HelioTail Connect", {status:404});
    }
    const stub = env.ROOMS.get(env.ROOMS.idFromName(match[2]));
    return stub.fetch(req);
  }
};

export class Room extends DurableObject {
  async fetch(req) {
    if (req.method==="POST") return this.exchange(req);
    const host = new URL(req.url).pathname.startsWith("/v1/host/");
    const peers = this.ctx.getWebSockets();
    const now = Date.now();
    const first = peers[0]?.deserializeAttachment();
    if (host ? peers.length : (peers.length !== 1 || !first.host || first.paired || now >= first.until))
      return new Response(null, {status:409});
    const pair = new WebSocketPair();
    const until = now + (host ? 180000 : 3600000);
    this.ctx.acceptWebSocket(pair[1]);
    pair[1].serializeAttachment({host, until, paired: !host, bytes:0, frames:0});
    if (!host) peers[0].serializeAttachment({...first, until, paired:true});
    await this.ctx.storage.setAlarm(until);
    return new Response(null, {status:101, webSocket:pair[0]});
  }
  // This queue holds only encrypted TLS records, in memory. An HTTP response
  // can be lost, so retries repeat the same index and must not append twice.
  async exchange(req) {
    const host=new URL(req.url).pathname.startsWith("/v2/host/");
    const token=req.headers.get("X-Link") || "";
    const op=req.headers.get("X-Action");
    const fail=status=>new Response(null,{status});
    if (!/^[a-f0-9]{64}$/.test(token)) return fail(400);
    const data=await req.arrayBuffer();
    if (data.byteLength>262144) return fail(413);
    const now=Date.now();
    const make=()=>({token,queue:[],received:0,acked:0,bytes:0,buffered:0,requests:0});
    if (!this.stream && host && op==="open") {
      this.stream={a:make(),b:null,until:now+180000};
    }
    const stream=this.stream;
    if (!stream || stream.closed || now>=stream.until) return fail(410);
    if (!host && !stream.b && op==="open") {
      stream.b=make();
      stream.until=now+3600000;
    }
    const [me,peer]=host?[stream.a,stream.b]:[stream.b,stream.a];
    if (!me || me.token!==token) return fail(409);
    if (++me.requests>20000) return fail(429);
    if (op==="close") {this.stream={closed:true};return fail(204)}
    if (op==="open") {await this.ctx.storage.setAlarm(stream.until);return fail(204)}
    if (op!=="sync") return fail(400);
    const tx=Number(req.headers.get("X-Tx")),rx=Number(req.headers.get("X-Rx"));
    if (![tx,rx].every(n=>Number.isSafeInteger(n)&&n>=0) || tx>me.received ||
        rx>(peer?.received??0) || rx<(peer?.acked??0)) return fail(409);
    if (peer) {
      while (peer.acked<rx) {
        peer.buffered-=peer.queue.shift().byteLength;
        peer.acked++;
      }
    }
    if (data.byteLength && tx===me.received) {
      if (me.bytes+data.byteLength>160*1024*1024) return fail(413);
      if (me.buffered+data.byteLength<=1048576 && me.queue.length<64) {
        me.queue.push(data);me.received++;
        me.bytes+=data.byteLength;me.buffered+=data.byteLength;
      }
    }
    const body=peer?.queue[0]??null;
    return new Response(body,{headers:{"X-Ack":String(me.received),"X-Index":String(rx),
      "Content-Type":"application/octet-stream","Cache-Control":"no-store, no-transform"}});
  }
  webSocketMessage(ws, message) {
    const state = ws.deserializeAttachment();
    const other = this.ctx.getWebSockets().find(p => p !== ws);
    if (!other || !state.paired || Date.now() >= state.until ||
        !(message instanceof ArrayBuffer) || !message.byteLength || message.byteLength > 65536 ||
        (state.bytes += message.byteLength) > 160*1024*1024 || ++state.frames > 40000) {
      this.shutdown(); return;
    }
    ws.serializeAttachment(state);
    other.send(message);
  }
  async alarm() {
    if (this.stream && Date.now()>=this.stream.until) this.stream={closed:true};
    // A previous alarm can race a successful join.
    const sockets = this.ctx.getWebSockets();
    if (sockets.length && sockets[0].deserializeAttachment().until <= Date.now()) this.shutdown();
  }
  webSocketClose() { this.shutdown(); }
  webSocketError() { this.shutdown(); }
  shutdown() {
    for (const ws of this.ctx.getWebSockets()) {
      try { ws.close(1000, "Session closed"); } catch {}
    }
  }
}
