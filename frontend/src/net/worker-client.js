// Same interface as ServerClient, backed by the Python engine running in a Web Worker (Pyodide).
import { decodeFrame } from "./protocol.js";

export class WorkerClient {
  constructor() {
    this.base = "in-browser engine";
    this.kind = "browser";
    this.handlers = { hello: [], frame: [], status: [], message: [], progress: [], error: [] };
    this.pending = new Map();
    this.nextId = 1;
    this.labHandler = null;
  }

  on(event, fn) {
    (this.handlers[event] ||= []).push(fn);
    return this;
  }

  emit(event, data) {
    for (const fn of this.handlers[event] || []) fn(data);
  }

  connect() {
    try {
      this.worker = new Worker(new URL("./engine-worker.js", import.meta.url), { type: "module" });
    } catch (err) {
      setTimeout(() => this.fail(err?.message || "this browser cannot run module workers"));
      return;
    }
    // Before the first hello an uncaught error means the engine cannot start. Later it is one failed
    // message, and the engine keeps running.
    this.worker.onerror = (ev) => {
      if (this.started) console.error("[engine worker]", ev.message || ev);
      else this.fail(ev.message || "the engine worker could not start");
    };
    this.worker.onmessage = (ev) => {
      const m = ev.data;
      switch (m.type) {
        case "status":
          this.emit("status", m.status);
          this.emit("message", m.text);
          break;
        case "progress": // start-up stage and bytes downloaded, see engine-worker.js
          this.emit("progress", { stage: m.stage, fraction: m.fraction, bytes: m.bytes });
          break;
        case "hello":
          this.started = true;
          this.emit("hello", m.data);
          break;
        case "frame":
          this.emit("frame", decodeFrame(m.buffer));
          break;
        case "lab":
          this.labHandler?.(decodeFrame(m.buffer));
          break;
        case "response": {
          const p = this.pending.get(m.id);
          if (!p) break;
          this.pending.delete(m.id);
          if (m.status === 200) p.resolve(m.data);
          else p.reject(new Error(m.detail || `error ${m.status}`));
          break;
        }
        case "snapshot":
          this.saveBlob(new Blob([m.buffer], { type: "application/octet-stream" }), "lifesynth-snapshot.npz");
          break;
        case "error":
          this.fail(m.text);
          break;
        default:
          break;
      }
    };
    this.worker.postMessage({ type: "boot", base: new URL("./", location.href).href });
  }

  fail(text) {
    this.emit("status", "offline");
    this.emit("message", `The in-browser engine failed: ${text}`);
    this.emit("error", text);
  }

  request(method, path, body) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ type: "request", id, method, path, body });
    });
  }

  get(path) {
    return this.request("GET", path);
  }

  post(path, body) {
    return this.request("POST", path, body ?? {});
  }

  downloadSnapshot() {
    this.worker.postMessage({ type: "snapshot" });
  }

  saveBlob(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  openLab({ mode, preset, size = 128 }, onFrame) {
    this.labHandler = onFrame;
    this.worker.postMessage({ type: "lab", cmd: "open", mode, preset, size });
    return {
      send: (msg) => this.worker.postMessage({ type: "lab", cmd: "msg", msg }),
      close: () => {
        this.labHandler = null;
        this.worker.postMessage({ type: "lab", cmd: "close" });
      },
    };
  }

  close() {
    this.worker?.terminate();
  }
}
