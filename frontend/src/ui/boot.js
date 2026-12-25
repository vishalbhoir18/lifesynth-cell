// Start-up status: how far the engine has got, shown in the welcome dialog and in a small card over
// the dish. The same state can be shown in several places at once (see mount()).
import { icon } from "./icons.js";

// Stages reported by net/engine-worker.js, with their share of the progress bar.
const STAGES = [
  { key: "runtime", label: "Python", doing: "Downloading Python for the browser", range: [0, 38] },
  { key: "packages", label: "NumPy & SciPy", doing: "Downloading NumPy and SciPy", range: [38, 86] },
  { key: "engine", label: "Engine", doing: "Loading the Lifesynth Cell engine", range: [86, 90] },
  { key: "seed", label: "First cells", doing: "Seeding the dish with its first organisms", range: [90, 100] },
];
const DOWNLOAD_MB = 30;

const TEMPLATE = (repoUrl) => `
  <div class="boot-head">
    <span class="boot-ico" aria-hidden="true"></span>
    <div class="boot-text"><b class="boot-title"></b><span class="boot-detail"></span></div>
    <span class="boot-pct"></span>
    <button class="primary boot-go"></button>
  </div>
  <div class="boot-bar" role="progressbar" aria-label="Engine start-up" aria-valuemin="0" aria-valuemax="100"><i></i></div>
  <div class="boot-foot">
    <ol class="boot-stages">${STAGES.map((s) => `<li data-stage="${s.key}"><i></i>${s.label}</li>`).join("")}</ol>
    <details class="boot-server">
      <summary>Bigger, faster worlds: run the server</summary>
      <div>On your own computer, from a copy of the repository:
        <pre>pip install -e backend
lifesynth serve      # then open http://localhost:8000</pre>
        <a href="${repoUrl}#quick-start" target="_blank" rel="noopener">Full instructions on GitHub</a></div>
    </details>
  </div>
  <p class="boot-note">The real Python engine runs right in your browser (WebAssembly). The download is cached after the first visit.</p>
  <p class="boot-pending"></p>`;

export class BootStatus {
  constructor({ onStart, repoUrl }) {
    this.onStart = onStart;
    this.repoUrl = repoUrl;
    this.mounts = new Set();
    // phase: connecting | loading | waiting (for a server) | ask (data saver) | error | live
    this.state = { phase: "connecting", stage: null, fraction: 0, bytes: 0, pending: null, message: "", via: null };
  }

  // Show the status inside `host`; returns a function that removes it again.
  mount(host) {
    host.innerHTML = TEMPLATE(this.repoUrl);
    host.classList.add("boot");
    host.querySelector(".boot-go").onclick = () => this.onStart?.();
    this.mounts.add(host);
    this.paint(host);
    return () => {
      this.mounts.delete(host);
      host.innerHTML = "";
    };
  }

  set(patch) {
    Object.assign(this.state, patch);
    for (const host of this.mounts) this.paint(host);
  }

  percent() {
    const s = this.state;
    if (s.phase === "live") return 100;
    const stage = STAGES.find((x) => x.key === s.stage);
    if (!stage) return 0;
    const [lo, hi] = stage.range;
    return lo + (hi - lo) * Math.min(1, Math.max(0, s.fraction ?? 0));
  }

  view() {
    const s = this.state;
    const stage = STAGES.find((x) => x.key === s.stage);
    const mb = `${(s.bytes / 1e6).toFixed(1)} MB of about ${DOWNLOAD_MB} MB`;
    switch (s.phase) {
      case "loading": {
        const downloading = stage && (stage.key === "runtime" || stage.key === "packages");
        return { ico: "spin", title: "Starting your dish", detail: `${stage?.doing ?? "Starting the engine"}…${downloading ? ` ${mb}` : ""}` };
      }
      case "waiting":
        return { ico: "spin", title: "Waiting for the server", detail: s.message, button: "Run in your browser instead" };
      case "ask":
        return { ico: "play", title: "Ready when you are", detail: `The engine downloads about ${DOWNLOAD_MB} MB the first time. Your browser asked to save data, so it waits for you.`, button: "Start the dish" };
      case "error":
        return { ico: "warn", title: "The engine could not start", detail: s.message, button: "Try again" };
      case "live":
        return { ico: "check", title: "Your dish is live",
          detail: s.via === "server" ? "Connected to your Lifesynth server." : "The real engine is running in your browser." };
      default:
        return { ico: "spin", title: "Starting your dish", detail: "Getting ready…" };
    }
  }

  paint(host) {
    const s = this.state;
    const v = this.view();
    const pct = this.percent();
    const loading = s.phase === "loading" || s.phase === "connecting";
    host.dataset.phase = s.phase;
    const ico = host.querySelector(".boot-ico");
    if (ico.dataset.ico !== v.ico) {
      ico.dataset.ico = v.ico;
      ico.innerHTML = v.ico === "spin" ? '<span class="spinner"></span>' : icon({ check: "check", warn: "info", play: "play" }[v.ico]);
    }
    host.querySelector(".boot-title").textContent = v.title;
    host.querySelector(".boot-detail").textContent = v.detail;
    host.querySelector(".boot-pct").textContent = s.phase === "loading" ? `${Math.round(pct)}%` : "";
    const bar = host.querySelector(".boot-bar");
    bar.hidden = !(loading || s.phase === "live" || s.phase === "error");
    bar.classList.toggle("busy", s.phase === "connecting" || (s.phase === "loading" && s.fraction == null));
    bar.setAttribute("aria-valuenow", String(Math.round(pct)));
    bar.firstElementChild.style.width = `${pct.toFixed(1)}%`;
    const at = STAGES.findIndex((x) => x.key === s.stage);
    const stages = host.querySelector(".boot-stages");
    stages.hidden = !(s.phase === "loading" || s.phase === "error");
    stages.querySelectorAll("li").forEach((li, i) => {
      const done = s.phase === "live" || i < at;
      li.className = done ? "done" : i === at ? (s.phase === "error" ? "failed" : "active") : "";
    });
    const pending = host.querySelector(".boot-pending");
    pending.textContent = s.pending && s.phase !== "live" ? `Next: ${s.pending}, as soon as the dish is ready.` : "";
    pending.hidden = !pending.textContent;
    host.querySelector(".boot-note").hidden = !(loading || s.phase === "error") || s.via === "server";
    const go = host.querySelector(".boot-go");
    go.textContent = v.button ?? "";
    go.hidden = !v.button;
    host.querySelector(".boot-foot").hidden = s.phase === "live";
  }
}
