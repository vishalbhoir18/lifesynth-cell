// Runs the real Python engine (backend/lifesynth) inside the browser with Pyodide (WebAssembly).
// It answers the same /api requests as server.py and produces the same binary frames, so the rest
// of the frontend cannot tell the difference. Used on GitHub Pages or with ?engine=browser.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
// Bytes fetched by the two download stages with this Pyodide version: pyodide.asm.wasm,
// python_stdlib.zip and pyodide-lock.json, then the NumPy and SciPy wheels. They only steer the
// progress bar, so they need updating with PYODIDE only roughly.
const STAGE_BYTES = { runtime: 12.3e6, packages: 17.0e6 };

const BOOTSTRAP = String.raw`
import sys, json, urllib.parse
sys.path.insert(0, "/engine")
from lifesynth import World, WorldConfig, api
from lifesynth.protocol import world_frame, lab_frame
from lifesynth.lenia import Lab

SPEEDS = (0.25, 0.5, 1, 2, 4, 8, 16, 0)

class Host:
    def __init__(self):
        self.world = World(WorldConfig())
        self.paused = False
        self.speed = 1.0
        self.seq = 0
    def control(self, action, value=None, config=None):
        if action == "pause": self.paused = True
        elif action == "resume": self.paused = False
        elif action == "toggle": self.paused = not self.paused
        elif action == "step": self.world.step(int(value or 1))
        elif action == "speed":
            v = float(value)
            if v not in SPEEDS: raise ValueError(f"speed must be one of {SPEEDS}")
            self.speed = v
        elif action == "reset":
            cfg = WorldConfig.from_dict({**self.world.cfg.to_dict(), **(config or {})})
            self.world = World(cfg)
        else: raise ValueError(f"unknown action {action!r}")
        return {"paused": self.paused, "speed": self.speed, "tick": self.world.tick}

host = Host()
lab = None

def hello_json():
    return json.dumps({"type": "hello", "readonly": False, "engine": "pyodide", **api.describe(host.world)})

def step(n):
    host.world.step(int(n))
    host.history.record(host.world)

def frame(tps, step_ms):
    host.seq += 1
    return world_frame(host.world, fields=(host.seq % 8 == 1), extra={
        "paused": host.paused, "speed": host.speed, "tps": round(tps, 1), "step_ms": round(step_ms, 2),
        "readonly": False, "engine": "pyodide"})

def snapshot():
    import io
    buf = io.BytesIO()
    host.world.save(buf)
    return buf.getvalue()

def request(method, path, body_json):
    u = urllib.parse.urlparse(path)
    q = dict(urllib.parse.parse_qsl(u.query))
    p = u.path
    body = json.loads(body_json) if body_json else {}
    w = host.world
    try:
        if p == "/api/info": out = {**api.describe(w), "readonly": False}
        elif p == "/api/state": out = {"paused": host.paused, "speed": host.speed, "timeline": host.history.info(w), **api.summary(w)}
        elif p == "/api/timeline": out = host.history.info(w)
        elif p == "/api/timeline/export": out = host.history.export()
        elif p == "/api/history": out = api.history(w, int(q.get("since", -1)), int(q.get("limit", 2000)))
        elif p == "/api/events": out = api.events(w, int(q.get("since", 0)))
        elif p == "/api/phylogeny": out = api.phylogeny(w, int(q.get("min_peak", 3)))
        elif p == "/api/species": out = api.species_list(w, q.get("alive") == "true")
        elif p.startswith("/api/organism/"):
            out = api.organism_detail(w, int(p.rsplit("/", 1)[1]))
            if out is None: return json.dumps({"status": 404, "detail": "organism not found (it may have died)"})
        elif p == "/api/control": out = host.control(body.get("action"), body.get("value"), body.get("config"))
        elif p == "/api/config": out = {"applied": api.apply_config(w, body)}
        elif p == "/api/spawn":
            out = api.spawn(w, str(body.get("kind", "algae")), float(body.get("x", 0)), float(body.get("y", 0)),
                            int(body.get("count", 1)))
        elif p == "/api/nutrients": out = api.nutrient_pulse(w, float(body.get("amount", 0)))
        elif p == "/api/vcell/info": out = api.vcell_info()
        elif p == "/api/vcell/simulate": out = api.vcell_simulate(body)
        elif p == "/api/vcell/release": out = api.release_strain(w, body)
        elif p == "/api/strains": out = api.strains(w)
        else: return json.dumps({"status": 404, "detail": f"unknown endpoint {p}"})
    except PermissionError as exc:
        return json.dumps({"status": 403, "detail": str(exc)})
    except (ValueError, KeyError) as exc:
        return json.dumps({"status": 400, "detail": str(exc)})
    return json.dumps({"status": 200, "data": out})

def lab_open(mode, preset, size):
    global lab
    lab = Lab(mode, preset or None, int(size))
    lab.paused = False
    lab.speed = 1

def lab_command(msg_json):
    global lab
    msg = json.loads(msg_json)
    cmd = msg.get("cmd")
    if lab is None: return
    if cmd == "reset":
        if msg.get("mode") and msg["mode"] != lab.mode:
            lab_open(msg["mode"], msg.get("preset"), lab.size)
        else:
            lab.reset(msg.get("preset", lab.preset))
    elif cmd == "stamp": lab.stamp(float(msg.get("x", 0.5)), float(msg.get("y", 0.5)), msg.get("kind", "auto"))
    elif cmd == "params": lab.set_params(msg.get("params", {}))
    elif cmd == "speed": lab.speed = max(1, min(int(msg.get("value", 1)), 16))
    elif cmd == "pause": lab.paused = bool(msg.get("value", not lab.paused))

def lab_tick():
    if lab is None: return None
    if not lab.paused: lab.step(lab.speed)
    return lab_frame(lab, {"paused": lab.paused, "speed": lab.speed})
`;

let py = null;
let labOpen = false;
const state = { paused: false, speed: 1 };

const post = (msg, transfer) => self.postMessage(msg, transfer || []);
const status = (text) => post({ type: "status", status: "connecting", text });

function bytesOf(proxy) {
  const view = proxy.toJs();
  proxy.destroy();
  return view.slice(); // standalone, transferable buffer
}

// ------------------------------------------------------------------ start-up progress
// Stages: runtime (Python itself), packages (NumPy, SciPy), engine (our modules), seed (the world).
// Every fetch in this worker is counted, so the page can show a real progress bar.
const progress = { stage: null, stageStart: 0, bytes: 0, lastPost: 0, done: 0, total: 0 };

function report(stage) {
  if (stage && stage !== progress.stage) {
    Object.assign(progress, { stage, stageStart: progress.bytes, done: 0, total: 0 });
  }
  const p = progress;
  const expected = STAGE_BYTES[p.stage];
  let fraction = null; // unknown: the page shows the stage as busy
  if (expected) fraction = Math.min(0.99, (p.bytes - p.stageStart) / expected);
  else if (p.total) fraction = p.done / p.total;
  p.lastPost = performance.now();
  post({ type: "progress", stage: p.stage, fraction, bytes: p.bytes });
}

function count(n) {
  progress.bytes += n;
  if (performance.now() - progress.lastPost > 120) report();
}

const realFetch = self.fetch.bind(self);
const SRI = /^sha256-([A-Za-z0-9+/]+={0,2})$/;
const base64 = (bytes) => btoa(String.fromCharCode(...bytes));

async function countClone(res) {
  try {
    const reader = res.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      count(value.byteLength);
    }
  } catch {
    /* the original response reports its own errors */
  }
}

self.fetch = async (input, init) => {
  const sri = init?.integrity && self.crypto?.subtle ? SRI.exec(init.integrity.trim()) : null;
  if (!sri) {
    const res = await realFetch(input, init);
    if (res.ok && res.body) countClone(res.clone());
    return res;
  }
  // Pyodide fetches packages with a sha256 integrity check, and such a fetch resolves only once the
  // whole file has arrived. Stream it here instead, for the progress bar, and check the same hash
  // before handing the bytes over.
  const { integrity, ...rest } = init;
  const res = await realFetch(input, rest);
  if (!res.ok || !res.body) return res;
  const reader = res.body.getReader();
  const parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    size += value.byteLength;
    count(value.byteLength);
  }
  const body = new Uint8Array(size);
  let at = 0;
  for (const part of parts) {
    body.set(part, at);
    at += part.byteLength;
  }
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", body));
  if (base64(digest) !== sri[1]) throw new TypeError(`Integrity check failed for ${res.url || String(input)}`);
  return new Response(body, { status: res.status, statusText: res.statusText, headers: res.headers });
};

async function boot({ base }) {
  try {
    status("Downloading Python for the browser (Pyodide)…");
    report("runtime");
    const { loadPyodide } = await import(/* @vite-ignore */ `${PYODIDE}pyodide.mjs`);
    py = await loadPyodide({ indexURL: PYODIDE });
    status("Loading NumPy and SciPy…");
    report("packages");
    await py.loadPackage(["numpy", "scipy"]);
    status("Loading the Lifesynth Cell engine…");
    report("engine");
    const manifest = await (await fetch(`${base}engine/manifest.json`)).json();
    progress.total = manifest.files.length;
    py.FS.mkdirTree("/engine/lifesynth");
    await Promise.all(
      manifest.files.map(async (f) => {
        py.FS.writeFile(`/engine/${f}`, await (await fetch(`${base}engine/${f}`)).text());
        progress.done += 1;
        report();
      }),
    );
    status("Seeding the dish…");
    report("seed");
    py.runPython(BOOTSTRAP);
    post({ type: "hello", data: JSON.parse(py.globals.get("hello_json")()) });
    post({ type: "status", status: "live", text: "in-browser engine" });
    loop();
  } catch (err) {
    post({ type: "error", text: String(err?.message || err) });
  }
}

async function loop() {
  const step = py.globals.get("step");
  const frame = py.globals.get("frame");
  const labTick = py.globals.get("lab_tick");
  const host = py.globals.get("host");
  let last = performance.now();
  let lastFrame = 0;
  let rateStart = last;
  let debt = 0;
  let steps = 0;
  let stepMs = 0;
  let tps = 0;
  for (;;) {
    const now = performance.now();
    const elapsed = (now - last) / 1000;
    last = now;
    state.paused = host.paused;
    state.speed = host.speed;
    if (!state.paused && !labOpen) {
      const t0 = performance.now();
      let n;
      if (state.speed === 0) {
        n = 0;
        while (performance.now() - t0 < 45) {
          step(1);
          n++;
        }
      } else {
        const rate = 30 * state.speed;
        debt = Math.min(debt + rate * elapsed, Math.max(2, rate * 0.2));
        n = Math.floor(debt);
        debt -= n;
        if (n) step(n);
      }
      stepMs += performance.now() - t0;
      steps += n;
    }
    if (now - rateStart > 1000) {
      tps = (steps * 1000) / (now - rateStart);
      post({ type: "metrics", tps, stepMs: steps ? stepMs / steps : 0 });
      rateStart = now;
      stepMs = 0;
      steps = 0;
    }
    if (labOpen) {
      const proxy = labTick();
      if (proxy) {
        const bytes = bytesOf(proxy);
        post({ type: "lab", buffer: bytes.buffer }, [bytes.buffer]);
      }
    } else if (now - lastFrame > 66) {
      lastFrame = now;
      const bytes = bytesOf(frame(tps, steps ? stepMs / steps : 0));
      post({ type: "frame", buffer: bytes.buffer }, [bytes.buffer]);
    }
    await new Promise((r) => setTimeout(r, labOpen ? 30 : 6));
  }
}

self.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === "boot") return boot(m);
  if (!py) return post({ type: "response", id: m.id, status: 503, detail: "engine still loading" });
  if (m.type === "request") {
    const res = JSON.parse(py.globals.get("request")(m.method, m.path, m.body ? JSON.stringify(m.body) : ""));
    return post({ type: "response", id: m.id, ...res });
  }
  if (m.type === "snapshot") {
    const bytes = bytesOf(py.globals.get("snapshot")());
    return post({ type: "snapshot", buffer: bytes.buffer }, [bytes.buffer]);
  }
  if (m.type === "lab") {
    if (m.cmd === "open") {
      py.globals.get("lab_open")(m.mode, m.preset || "", m.size || 128);
      labOpen = true;
    } else if (m.cmd === "close") {
      labOpen = false;
    } else if (m.cmd === "msg") {
      py.globals.get("lab_command")(JSON.stringify(m.msg));
    }
  }
};
