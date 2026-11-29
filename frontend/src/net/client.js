// Connection to a Lifesynth Cell server: WebSocket for frames, REST for everything else.
// The server URL defaults to the page's own origin; override with ?server=http://host:8000
import { decodeFrame } from "./protocol.js";

export class ServerClient {
  constructor(base) {
    const param = new URLSearchParams(location.search).get("server");
    this.base = (param || base || location.origin).replace(/\/$/, "");
    this.wsBase = this.base.replace(/^http/, "ws");
    this.kind = "server";
    this.explicit = !!param;
    this.everConnected = false;
    this.handlers = { hello: [], frame: [], status: [], message: [] };
    this.socket = null;
    this.retry = 0;
    this.closed = false;
  }

  on(event, fn) {
    (this.handlers[event] ||= []).push(fn);
    return this;
  }

  emit(event, data) {
    for (const fn of this.handlers[event] || []) fn(data);
  }

  close() {
    this.closed = true;
    this.socket?.close();
  }

  downloadSnapshot() {
    const a = document.createElement("a");
    a.href = this.snapshotUrl();
    a.download = "";
    a.click();
  }

  connect() {
    this.emit("status", "connecting");
    const ws = new WebSocket(`${this.wsBase}/ws`);
    ws.binaryType = "arraybuffer";
    this.socket = ws;
    ws.onopen = () => {
      this.retry = 0;
      this.everConnected = true;
      this.emit("status", "live");
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data === "string") {
        const msg = JSON.parse(ev.data);
        if (msg.type === "hello") this.emit("hello", msg);
        return;
      }
      try {
        this.emit("frame", decodeFrame(ev.data));
      } catch (err) {
        console.warn("bad frame", err);
      }
    };
    ws.onclose = () => {
      if (this.closed) return;
      this.emit("status", "offline");
      const delay = Math.min(8000, 500 * 2 ** this.retry++);
      setTimeout(() => this.connect(), delay);
    };
    ws.onerror = () => ws.close();
  }

  async get(path) {
    const res = await fetch(`${this.base}${path}`);
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
    return res.json();
  }

  async post(path, body) {
    const res = await fetch(`${this.base}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body ?? {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || res.statusText);
    return data;
  }

  snapshotUrl() {
    return `${this.base}/api/snapshot`;
  }

  // A private Lenia / Game-of-Life session.
  openLab({ mode, preset, size = 128 }, onFrame) {
    const ws = new WebSocket(`${this.wsBase}/ws/lab?mode=${mode}&preset=${preset || ""}&size=${size}`);
    ws.binaryType = "arraybuffer";
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") onFrame(decodeFrame(ev.data));
    };
    return {
      send: (msg) => ws.readyState === 1 && ws.send(JSON.stringify(msg)),
      close: () => ws.close(),
    };
  }
}
