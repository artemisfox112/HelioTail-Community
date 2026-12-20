import { DurableObject } from "cloudflare:workers";

// No storage of application frames. A random room ID is independent of the inner TLS secret.
export default {
  async fetch(req, env) {
    const url = new URL(req.url);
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
