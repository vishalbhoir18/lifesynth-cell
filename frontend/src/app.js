// Wires the network client, the 3D stage and the UI together.
import * as THREE from "three";
import { ServerClient } from "./net/client.js";
import { WorkerClient } from "./net/worker-client.js";
import { LabView } from "./render/lab.js";
import { loadModels } from "./render/models.js";
import { OrganismRenderer } from "./render/organisms.js";
import { Dish, Stage } from "./render/scene.js";
import { renderAbout } from "./ui/about.js";
import { drawChart } from "./ui/charts.js";
import { GeneLab } from "./ui/genelab.js";
import { hydrateIcons, icon, setIcon } from "./ui/icons.js";
import { Inspector } from "./ui/inspector.js";
import { buildLegend } from "./ui/legend.js";
import { ecosystemStory } from "./ui/narrator.js";
import { Coach, modalOpen, prefs, showShortcuts, showWelcome, Tour } from "./ui/onboarding.js";
import { drawPhylogeny } from "./ui/phylogeny.js";
import { initTips } from "./ui/tips.js";
import { toast } from "./ui/toast.js";
import { decodeShareLink, encodeShareLink } from "./share-link.js";

const REPO_URL = "https://github.com/vishalbhoir18/lifesynth-cell";
function applyShareLink(app) { if (app._shareApplied) return; app._shareApplied = true; const sel = document.querySelector("#sel-preset"); const seedEl = document.querySelector("#inp-seed"); const link = decodeShareLink(location.search, { presets: [...sel.options].map((o) => o.value), schema: app.info.config }); if (link.preset) sel.value = link.preset; if (link.seed !== null) seedEl.value = link.seed; for (const [name, value] of Object.entries(link.params)) { const input = document.querySelector('[data-param="' + name + '"]'); if (input) { if (input.type === "checkbox") input.checked = !!value; else input.value = value; } app.client.post("/api/config", { [name]: value }); } if (link.preset || link.seed !== null || Object.keys(link.params).length) app.client.post("/api/control", { action: "reset", config: { preset: sel.value, seed: parseInt(seedEl.value, 10) || 0 } }); if (link.warnings.length) toast("Share link: " + link.warnings.join("; "), "warn"); }
const $ = (s) => document.querySelector(s);
function copyShareLink(app) { const params = {}; const defaults = {}; for (const p of app.info.config) { defaults[p.name] = p.default ?? p.value; const input = document.querySelector('[data-param="' + p.name + '"]'); if (input) params[p.name] = input.type === "checkbox" ? input.checked : input.value; } const qs = encodeShareLink({ preset: document.querySelector("#sel-preset").value, seed: document.querySelector("#inp-seed").value, engine: app.info.engine || app.info.version, params, defaults }); const url = location.origin + location.pathname + "?" + qs; if (navigator.clipboard) navigator.clipboard.writeText(url).then(() => toast("Share link copied"), () => toast(url)); else toast(url); }
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ROLE_COLORS = ["#5fd16b", "#4fd1c5", "#ffd166", "#ff6f6f"];
const ROLE_NAMES = ["producer", "herbivore", "omnivore", "carnivore"];
const TABS = ["ecosystem", "genelab", "lab", "tree", "about"];
const EVENT_ICON = {
  speciation: "dna", extinction: "skull", multicellularity: "trophy", predation: "hunt", abiogenesis: "sparkle",
  intervention: "flask",
};
const EVENT_TITLE = {
  speciation: "A new species", extinction: "Extinction", multicellularity: "New record", predation: "The first hunt",
  abiogenesis: "Life returns",
};

export class App {
  constructor() {
    this.info = null;
    this.header = null;
    this.history = [];
    this.lastHistoryTick = -1;
    this.eventSeq = 0;
    this.events = [];
    this.eventsPrimed = false;
    this.lastToast = 0;
    this.selectedId = null;
    this.follow = false;
    this.tool = "inspect";
    this.tab = "ecosystem";
    this.lab = null;
    this.speciesNames = new Map();
    this.everHovered = false;
    this.everSelected = false;
    this.tour = null;
    this.raycaster = new THREE.Raycaster();
    this.plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  }

  async start() {
    hydrateIcons(document);
    initTips();
    setIcon($("#day-icon"), "sun");
    if (prefs.get("ls.legend") === "closed") this.toggleLegend(false);
    this.stage = new Stage($("#view"));
    $("#connect-msg").textContent = "Loading the Blender organism models…";
    this.models = await loadModels("./models/", (p) => {
      $("#connect-msg").textContent = `Loading the Blender organism models… ${Math.round(p * 100)}%`;
    });
    $("#connect-msg").textContent = "Looking for a Lifesynth Cell server…";
    this.dish = new Dish(this.stage, this.models);
    this.labView = new LabView(this.stage);
    const inBrowser = new URLSearchParams(location.search).get("engine") === "browser";
    this.useClient(inBrowser ? new WorkerClient() : new ServerClient());
    this.bindUi();
    let last = performance.now();
    const loop = (now) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      this.organisms?.update(now);
      this.followCamera();
      this.stage.render(dt);
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
    setInterval(() => this.pollHistory(), 2000);
    setInterval(() => this.pollEvents(), 2500);
    setInterval(() => this.pollInspector(), 700);
    setInterval(() => this.pollSpecies(), 5000);
    setInterval(() => this.tab === "tree" && this.drawTree(), 3000);
  }

  // ------------------------------------------------------------------ connection
  useClient(client) {
    this.client?.close?.();
    this.client = client;
    client
      .on("status", (s) => this.onStatus(s))
      .on("message", (text) => ($("#connect-msg").textContent = text))
      .on("hello", (info) => this.onHello(info))
      .on("frame", (f) => this.onFrame(f));
    client.connect();
  }

  onStatus(s) {
    if (this.lab && s !== "live") this.lab = null;
    const dot = $("#status");
    dot.className = `status ${s === "live" ? "live" : ""}`;
    dot.dataset.tip = s === "live" ? "Connected: the simulation is live" : `Connection: ${s}`;
    const c = this.client;
    if (s === "offline" && c.kind === "server" && !c.everConnected) {
      $("#connect h2").textContent = c.explicit ? "Server unreachable" : "Start the dish";
      $("#connect-msg").textContent = c.explicit
        ? `Could not reach the server at ${c.base}.`
        : "No Lifesynth Cell server is running here.";
      $("#connect-choice").classList.toggle("hidden", c.explicit);
    }
  }

  onHello(info) {
    const first = !this.info;
    this.info = info;
    this.dayLength = info.config.find((p) => p.name === "day_length")?.value ?? 1800;
    if (first) {
      this.organisms = new OrganismRenderer(this.stage, this.models, info.cell_types);
      this.inspector = new Inspector($("#inspector"), info);
      this.genelab = new GeneLab($("#genelab"), this);
      this.inspector.onClose = () => this.select(null);
      this.inspector.onFollow = (on) => {
        this.follow = on;
        this.followZoom = on;
      };
      $("#sel-archetype").innerHTML = info.presets.archetypes
        .map((a) => `<option value="${a.key}">${esc(a.name)} (${a.role})</option>`)
        .join("");
      this.buildParams(info.config); applyShareLink(this);
      renderAbout($("#overlay"), REPO_URL);
      $("#overlay").classList.add("hidden");
      buildLegend($("#legend-body"), info.cell_types, $("#sel-color").value);
      this.coach = new Coach(this);
      this.updateTipsLabel();
      if (prefs.get("ls.welcome") !== "seen") setTimeout(() => !modalOpen() && showWelcome(this), 900);
    } else {
      this.buildParams(info.config); applyShareLink(this);
    }
    const ro = !!info.readonly;
    $("#transport").classList.toggle("hidden", ro);
    $("#tools").classList.toggle("hidden", ro);
    $("#engine-badge").classList.toggle("hidden", info.engine !== "pyodide");
    this.history = [];
    this.lastHistoryTick = -1;
    this.pollHistory();
    this.pollEvents();
    this.pollSpecies();
  }

  onFrame(frame) {
    if (!this.organisms) return;
    const h = frame.header;
    if (this.header && h.tick < this.header.tick) {
      // The world was reset or a snapshot loaded.
      this.history = [];
      this.lastHistoryTick = -1;
      this.events = [];
      this.eventSeq = 0;
      this.eventsPrimed = false;
      $("#event-list").innerHTML = `<li class="empty">A new world has begun. Milestones will appear here.</li>`;
      this.select(null);
    }
    this.header = h;
    this.organisms.ingest(frame);
    if (frame.nutrients) this.dish.setFields(frame);
    if (this.dish.radius !== h.dish_radius) {
      this.dish.setRadius(h.dish_radius);
      this.stage.camera.position.set(0, h.dish_radius * 1.45, h.dish_radius * 1.4);
    }
    this.stage.setDaylight(h.day_factor);
    $("#connect").classList.add("hidden");
    const isDay = h.day_phase > 0.2 && h.day_phase < 0.8;
    $("#clock-day").textContent = `Day ${Math.floor(h.day) + 1}`;
    setIcon($("#day-icon"), isDay ? "sun" : "moon");
    $("#day-icon").classList.toggle("night", !isDay);
    $("#day-progress").style.width = `${(h.day_phase * 100).toFixed(1)}%`;
    $("#clock-tps").textContent = h.paused ? "paused" : `${h.tps} steps/s`;
    setIcon($("#btn-play"), h.paused ? "play" : "pause");
    $("#btn-play").classList.toggle("paused", !!h.paused);
    const sel = $("#sel-speed");
    if (document.activeElement !== sel) sel.value = String(h.speed);
    this.renderCards();
    if (h.event_seq > this.eventSeq) this.pollEvents();
  }

  // ------------------------------------------------------------------ cards & charts
  renderCards() {
    const h = this.header;
    const s = this.history[this.history.length - 1] || {};
    const cards = [
      ["population", h.population, "Living organisms in the dish right now"],
      ["species", h.species_alive, "Distinct species alive. New ones appear as genomes drift apart."],
      ["cells", h.cells, "Total number of cells in all organisms"],
      ["algae", s.algae ?? "–", "Algae particles: the food at the base of the food web"],
      ["generation", s.max_generation ?? "–", "The most advanced generation: how many ancestors deep evolution has gone"],
      ["cells / body", s.mean_cells ?? "–", "Average body size in cells. Higher means more multicellular life."],
    ];
    const host = $("#cards");
    if (host.children.length !== cards.length) {
      host.innerHTML = cards
        .map(([k, , tip]) => `<div class="card" data-tip="${esc(tip)}"><b>–</b><span>${k}</span></div>`)
        .join("");
    }
    cards.forEach(([, v], i) => {
      const b = host.children[i].firstElementChild;
      const text = typeof v === "number" ? v.toLocaleString() : v;
      if (b.textContent !== text) b.textContent = text;
    });
  }

  async pollHistory() {
    if (!this.info || document.hidden || this.historyInFlight) return;
    this.historyInFlight = true;
    try {
      const rows = (await this.client.get(`/api/history?since=${this.lastHistoryTick}`)).filter(
        (r) => r.tick > this.lastHistoryTick,
      );
      if (!rows.length) return;
      this.history.push(...rows);
      if (this.history.length > 4000) this.history.splice(0, this.history.length - 4000);
      this.lastHistoryTick = rows[rows.length - 1].tick;
      this.drawCharts();
      $("#narrator").innerHTML = ecosystemStory(this.history, this.header);
      this.genelab?.onHistory();
    } catch {
      /* server busy or offline */
    } finally {
      this.historyInFlight = false;
    }
  }

  async pollSpecies() {
    if (!this.info || document.hidden || this.tab !== "ecosystem") return;
    try {
      const list = await this.client.get("/api/species?alive=true");
      this.speciesNames = new Map(list.map((s) => [s.id, s]));
    } catch {
      /* ignore */
    }
  }

  drawCharts() {
    if (this.tab !== "ecosystem" || !this.info) return;
    let rows = this.history;
    const step = Math.ceil(rows.length / 500);
    if (step > 1) rows = rows.filter((_, i) => i % step === 0 || i === rows.length - 1);
    const xs = rows.map((r) => r.tick);
    const col = (k) => rows.map((r) => r[k]);
    const xLabel = (t) => `day ${(t / this.dayLength).toFixed(1)}`;
    drawChart($("#chart-roles"), xs, [
      { name: "producers", color: ROLE_COLORS[0], values: col("autotrophs") },
      { name: "herbivores", color: ROLE_COLORS[1], values: col("herbivores") },
      { name: "omnivores", color: ROLE_COLORS[2], values: col("omnivores") },
      { name: "carnivores", color: ROLE_COLORS[3], values: col("carnivores") },
    ], { stacked: true, xLabel });
    drawChart($("#chart-diversity"), xs, [
      { name: "species alive", color: "#b07cff", values: col("species") },
      { name: "mean cells/organism", color: "#ffd166", values: col("mean_cells"), axis: "right" },
      { name: "largest body", color: "#ff9f5a", values: col("max_cells"), axis: "right", dash: true },
    ], { xLabel });
    drawChart($("#chart-biomass"), xs, [
      { name: "dissolved", color: "#1f6f8b", values: col("nutrient_biomass") },
      { name: "algae", color: "#5fd16b", values: col("algae_biomass") },
      { name: "detritus", color: "#a0523d", values: col("meat_biomass") },
      { name: "organisms", color: "#ff6fa3", values: col("organism_biomass") },
    ], { stacked: true, normalise: true, xLabel });
    const types = this.info.cell_types;
    drawChart($("#chart-celltypes"), xs, types.map((t, i) => ({
      name: t.name.toLowerCase(), color: t.color, values: rows.map((r) => r.cell_types[i]),
    })), { stacked: true, normalise: true, xLabel });
  }

  // ------------------------------------------------------------------ events
  async pollEvents() {
    if (!this.info || this.eventsInFlight) return;
    this.eventsInFlight = true;
    try {
      const rows = (await this.client.get(`/api/events?since=${this.eventSeq}`)).filter((e) => e.seq > this.eventSeq);
      if (!rows.length) {
        this.eventsPrimed = true;
        return;
      }
      this.eventSeq = rows[rows.length - 1].seq;
      this.events.push(...rows);
      this.events = this.events.slice(-80);
      $("#event-list").innerHTML = this.events
        .slice()
        .reverse()
        .map((e) => `<li class="${e.kind}"><span class="e-ico">${icon(EVENT_ICON[e.kind] || "flag")}</span>
          <span class="t">day ${(e.tick / this.dayLength + 1).toFixed(1)}</span>${esc(e.text)}</li>`)
        .join("");
      if (this.eventsPrimed) rows.slice(-2).forEach((e) => this.milestoneToast(e));
      this.eventsPrimed = true;
    } catch {
      /* ignore */
    } finally {
      this.eventsInFlight = false;
    }
  }

  milestoneToast(e) {
    if (!EVENT_TITLE[e.kind] || performance.now() - this.lastToast < 2500 || this.tour?.active) return;
    this.lastToast = performance.now();
    const action = e.kind === "speciation" ? { label: "Family tree", run: () => this.setTab("tree") } : null;
    toast(e.text, { kind: e.kind, title: EVENT_TITLE[e.kind], action });
  }

  // ------------------------------------------------------------------ selection & inspector
  select(id) {
    this.selectedId = id;
    this.selectedDead = false;
    if (id != null) this.everSelected = true;
    this.organisms?.setSelected(id);
    $("#right").classList.toggle("hidden", id == null);
    if (id == null) {
      this.follow = false;
      if (this.inspector) this.inspector.follow = false;
      this.inspector?.clear();
    } else {
      this.pollInspector();
    }
  }

  async pollInspector() {
    if (this.selectedId == null || this.selectedDead || document.hidden || this.inspectorInFlight) return;
    this.inspectorInFlight = true;
    const id = this.selectedId;
    try {
      const d = await this.client.get(`/api/organism/${id}`);
      if (id === this.selectedId) this.inspector.render(d);
    } catch {
      if (id !== this.selectedId) return;
      this.selectedDead = true; // stop polling a dead organism
      $("#inspector").innerHTML = `<div class="insp-head"><h2>Organism #${id}</h2><button class="close" id="insp-x" aria-label="Close">${icon("close")}</button></div>
        <p class="muted">It has died. Its body became detritus, and its matter is returning to the medium. Click another organism to continue.</p>`;
      $("#insp-x").onclick = () => this.select(null);
      this.organisms.setSelected(null);
      this.follow = false;
    } finally {
      this.inspectorInFlight = false;
    }
  }

  followCamera() {
    if (!this.follow || this.selectedId == null || !this.organisms) return;
    const p = this.organisms.poseOf(this.selectedId);
    if (!p) return;
    const target = new THREE.Vector3(p.x, 0, -p.y);
    const c = this.stage.controls;
    const cam = this.stage.camera;
    const delta = target.clone().sub(c.target).multiplyScalar(0.12);
    c.target.add(delta);
    cam.position.add(delta);
    // Glide in to a close-up the first time we follow.
    if (this.followZoom) {
      const offset = cam.position.clone().sub(c.target);
      const len = offset.length();
      if (Math.abs(len - 38) < 1) this.followZoom = false;
      else cam.position.copy(c.target).add(offset.setLength(len + (38 - len) * 0.06));
    }
  }

  // ------------------------------------------------------------------ pointer
  pointerToPlane(ev) {
    const rect = this.stage.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((ev.clientX - rect.left) / rect.width) * 2 - 1, -((ev.clientY - rect.top) / rect.height) * 2 + 1);
    this.raycaster.setFromCamera(ndc, this.stage.camera);
    const hit = new THREE.Vector3();
    return this.raycaster.ray.intersectPlane(this.plane, hit) ? hit : null;
  }

  pickTolerance() {
    return Math.max(2.5, this.stage.camera.position.distanceTo(this.stage.controls.target) * 0.03);
  }

  async onClick(ev) {
    const p = this.pointerToPlane(ev);
    if (!p) return;
    if (this.tab === "lab") {
      const g = this.labView.toGrid(p);
      if (g.x >= 0 && g.x <= 1 && g.y >= 0 && g.y <= 1) this.lab?.send({ cmd: "stamp", x: g.x, y: g.y });
      return;
    }
    if (this.tab !== "ecosystem") return;
    const x = p.x;
    const y = -p.z;
    if (this.tool === "inspect") {
      const hit = this.organisms.pick(x, y, this.pickTolerance());
      this.select(hit ? hit.id : null);
      return;
    }
    const kind = this.tool === "organism" ? $("#sel-archetype").value : this.tool;
    const count = this.tool === "organism" ? 3 : 6;
    try {
      await this.client.post("/api/spawn", { kind, x, y, count });
      const what = kind === "algae" ? "algae" : kind === "meat" ? "detritus" : $("#sel-archetype").selectedOptions[0]?.text.split(" (")[0];
      this.toast(`Added ${count} × ${what}`, { kind: "success" });
    } catch (err) {
      this.toast(err.message, { kind: "error" });
    }
  }

  onHover(ev, dragging) {
    const card = $("#hover-card");
    const canvas = this.stage.renderer.domElement;
    if (dragging || this.tab !== "ecosystem" || !this.organisms?.cur || this.tour?.active) {
      card.classList.add("hidden");
      return;
    }
    const p = this.pointerToPlane(ev);
    if (!p) {
      card.classList.add("hidden");
      return;
    }
    const x = p.x;
    const y = -p.z;
    const tol = this.pickTolerance();
    const hit = this.organisms.pick(x, y, tol * 0.8);
    let html = "";
    if (hit) {
      this.everHovered = true;
      const f = this.organisms.cur.frame;
      const j = hit.index;
      const O = f.orgs;
      const sp = this.speciesNames.get(O[j * 7 + 5]);
      const role = f.org_role ? ROLE_NAMES[f.org_role[j]] : "";
      const cells = O[j * 7 + 6];
      const strain = f.org_strain?.[j];
      html = `<b class="hc-name">${sp ? esc(sp.name) : "Organism"}</b>
        <div class="hc-meta">${role ? `<span class="role ${role}">${role}</span>` : ""}<span>${cells} cell${cells > 1 ? "s" : ""}</span>
          ${strain ? '<span class="eng">engineered</span>' : ""}</div>
        <div class="hc-bars"><span>energy</span><i><b style="width:${Math.round(O[j * 7 + 3] * 100)}%"></b></i>
          <span>health</span><i><b class="h" style="width:${Math.round(O[j * 7 + 4] * 100)}%"></b></i></div>
        <small>${this.tool === "inspect" ? "Click to look inside" : "Click to use the selected tool here"}</small>`;
      canvas.style.cursor = this.tool === "inspect" ? "pointer" : "crosshair";
    } else {
      const food = this.organisms.pickFood(x, y, tol * 0.6);
      if (food) {
        html = food.kind === 0
          ? `<b class="hc-name">Algae</b><small>Food at the base of the food web. It grows where light and nutrients meet.</small>`
          : `<b class="hc-name">Detritus</b><small>Remains of a dead organism. Scavengers eat it; the rest decomposes into nutrients.</small>`;
      }
      canvas.style.cursor = this.tool === "inspect" ? "default" : "crosshair";
    }
    if (!html) {
      card.classList.add("hidden");
      return;
    }
    if (card.innerHTML !== html) card.innerHTML = html;
    card.classList.remove("hidden");
    const w = card.offsetWidth;
    const hgt = card.offsetHeight;
    let left = ev.clientX + 18;
    let top = ev.clientY + 18;
    if (left + w > window.innerWidth - 8) left = ev.clientX - w - 14;
    if (top + hgt > window.innerHeight - 8) top = ev.clientY - hgt - 14;
    card.style.left = `${left}px`;
    card.style.top = `${top}px`;
  }

  toast(msg, opts = {}) {
    toast(msg, opts);
  }

  // ------------------------------------------------------------------ help, tours, tips
  startTour(name) {
    this.tour?.active && this.tour.end();
    $("#help-menu").classList.add("hidden");
    const go = () => {
      this.tour = new Tour(this, name);
      this.tour.start();
    };
    if (name === "genelab") {
      let tries = 0;
      const wait = () => (this.genelab?.result || tries++ > 30 ? go() : setTimeout(wait, 200));
      wait();
    } else {
      go();
    }
  }

  onTourEnd(name) {
    if (name === "ecosystem") this.toast("Tour complete. Hover and click organisms to explore.", { kind: "success" });
  }

  setSpeed(v) {
    this.client.post("/api/control", { action: "speed", value: v }).catch((e) => this.toast(e.message, { kind: "error" }));
    $("#sel-speed").value = String(v);
  }

  updateTipsLabel() {
    $("#tips-toggle-label").textContent = this.coach?.enabled === false ? "Turn tips on" : "Turn tips off";
  }

  toggleLegend(open) {
    const body = $("#legend-body");
    const want = open ?? body.classList.contains("collapsed");
    body.classList.toggle("collapsed", !want);
    $("#legend").classList.toggle("collapsed", !want);
    $("#legend-toggle").setAttribute("aria-expanded", String(want));
    prefs.set("ls.legend", want ? "open" : "closed");
  }

  // ------------------------------------------------------------------ tabs
  setTab(tab) {
    if (tab === this.tab) return;
    this.tab = tab;
    $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    const eco = tab === "ecosystem";
    const lab = tab === "lab";
    for (const sel of ["#left", "#events", "#toolbar", "#legend"]) $(sel).classList.toggle("hidden", !eco);
    $("#right").classList.toggle("hidden", !eco || this.selectedId == null);
    $("#labbar").classList.toggle("hidden", !lab);
    $("#hover-card").classList.add("hidden");
    $("#transport").style.visibility = lab ? "hidden" : "visible";
    this.stage.world.visible = !lab;
    this.labView.setVisible(lab);
    if (lab) {
      this.openLab();
      this.stage.controls.target.set(0, 0, 0);
      this.stage.camera.position.set(0, 190, 170);
    } else if (this.lab) {
      this.lab.close();
      this.lab = null;
    }
    const overlay = $("#overlay");
    if (tab === "about") {
      renderAbout(overlay, REPO_URL);
      overlay.classList.remove("hidden");
    } else if (tab === "tree") {
      overlay.innerHTML = `<button class="close" data-close="overlay" aria-label="Close">${icon("close")}</button>
        <h2>${icon("tree")} Phylogeny: the family tree</h2>
        <p class="sub">Every species that reached 3+ individuals. Time runs left to right; a branch is where a new species split from its parent.
          Line width shows peak population, and colour is the heritable pigment. Hover a line for details.</p>
        <canvas id="tree-canvas"></canvas>`;
      overlay.classList.remove("hidden");
      this.drawTree();
    } else {
      overlay.classList.add("hidden");
    }
    $("#genelab").classList.toggle("hidden", tab !== "genelab");
    if (tab === "genelab") this.genelab?.open();
    if (eco) {
      this.drawCharts();
      this.pollSpecies();
    }
  }

  setStrains(strains) {
    this.strains = strains;
    this.organisms?.setStrains(strains);
  }

  async drawTree() {
    try {
      const data = await this.client.get("/api/phylogeny");
      const canvas = $("#tree-canvas");
      if (!canvas) return;
      drawPhylogeny(canvas, data, (n, ev) => {
        const t = $("#tooltip");
        if (!n) return t.classList.add("hidden");
        t.innerHTML = `<b><i>${esc(n.name)}</i></b><br>appeared on day ${(n.born / this.dayLength + 1).toFixed(1)} · ${n.extinct ? `extinct on day ${(n.extinct / this.dayLength + 1).toFixed(1)}` : `${n.count} alive now`}<br>peak population ${n.peak} · ${n.cells} cells · diet ${n.diet < 0.35 ? "plants" : n.diet > 0.65 ? "meat" : "mixed"}`;
        t.style.left = `${ev.clientX + 14}px`;
        t.style.top = `${ev.clientY + 10}px`;
        t.classList.remove("hidden");
      });
    } catch {
      /* ignore */
    }
  }

  openLab() {
    const mode = $("#lab-mode").value;
    this.fillLabPresets(mode);
    const preset = $("#lab-preset").value;
    this.lab?.close();
    this.lab = this.client.openLab({ mode, preset, size: 128 }, (frame) => {
      this.labView.setFrame(frame);
      const h = frame.header;
      $("#lab-info").textContent = `${h.mode === "lenia" ? "Lenia" : "Game of Life"} · generation ${h.generation} · mass ${h.mass.toFixed(0)}. Click the surface to seed ${h.mode === "lenia" ? "an Orbium creature" : "a glider"}.`;
    });
    setTimeout(() => this.lab?.send({ cmd: "speed", value: Number($("#lab-speed").value) }), 300);
    $("#lab-params").classList.toggle("hidden", mode !== "lenia");
  }

  fillLabPresets(mode) {
    const presets = this.info?.lab?.modes?.[mode] ?? [];
    const sel = $("#lab-preset");
    if (sel.dataset.mode !== mode) {
      sel.innerHTML = presets.map((p) => `<option value="${p}">${p.replace(/_/g, " ")}</option>`).join("");
      sel.dataset.mode = mode;
    }
  }

  // ------------------------------------------------------------------ settings
  buildParams(schema) {
    const groups = {};
    for (const p of schema) {
      if (!p.live) continue;
      (groups[p.group] ||= []).push(p);
    }
    const timers = {};
    const html = Object.entries(groups)
      .map(([g, params]) => `<div class="param-group"><h4>${g}</h4>${params
        .map((p) => {
          const label = p.name.replace(/_/g, " ");
          if (p.type === "bool") {
            return `<div class="param" data-tip="${esc(p.desc)}"><label><input type="checkbox" data-param="${p.name}" ${p.value ? "checked" : ""}/> ${label}</label><span></span><div class="desc">${esc(p.desc)}</div></div>`;
          }
          const step = p.step ?? (p.type === "int" ? 1 : (p.max - p.min) / 100);
          return `<div class="param"><label for="p-${p.name}">${label}</label><output id="o-${p.name}">${p.value}</output>
            <input type="range" id="p-${p.name}" data-param="${p.name}" min="${p.min}" max="${p.max}" step="${step}" value="${p.value}"/>
            <div class="desc">${esc(p.desc)}</div></div>`;
        })
        .join("")}</div>`)
      .join("");
    $("#params").innerHTML = html;
    $$("#params [data-param]").forEach((el) => {
      el.addEventListener("input", () => {
        const name = el.dataset.param;
        const value = el.type === "checkbox" ? el.checked : Number(el.value);
        const out = $(`#o-${name}`);
        if (out) out.textContent = value;
        clearTimeout(timers[name]);
        timers[name] = setTimeout(async () => {
          try {
            await this.client.post("/api/config", { [name]: value });
            if (name === "day_length") this.dayLength = value;
          } catch (err) {
            this.toast(err.message, { kind: "error" });
          }
        }, 150);
      });
    });
  }

  // ------------------------------------------------------------------ bindings
  bindUi() {
    const canvas = this.stage.renderer.domElement;
    let down = null;
    let hoverRaf = 0;
    let lastMove = null;
    canvas.addEventListener("pointerdown", (ev) => {
      down = { x: ev.clientX, y: ev.clientY };
      $("#hover-card").classList.add("hidden");
    });
    canvas.addEventListener("pointerup", (ev) => {
      if (down && Math.hypot(ev.clientX - down.x, ev.clientY - down.y) < 5) this.onClick(ev);
      down = null;
    });
    canvas.addEventListener("pointermove", (ev) => {
      lastMove = ev;
      if (!hoverRaf) {
        hoverRaf = requestAnimationFrame(() => {
          hoverRaf = 0;
          this.onHover(lastMove, down != null);
        });
      }
    });
    canvas.addEventListener("pointerleave", () => $("#hover-card").classList.add("hidden"));
    $$("#tabs button").forEach((b) => (b.onclick = () => this.setTab(b.dataset.tab)));
    $$("#tools [data-tool]").forEach((b) => {
      b.onclick = () => {
        this.tool = b.dataset.tool;
        $$("#tools [data-tool]").forEach((x) => x.classList.toggle("active", x === b));
        canvas.style.cursor = this.tool === "inspect" ? "default" : "crosshair";
        if (this.tool !== "inspect") {
          const what = { algae: "drop algae", meat: "drop detritus", organism: "release 3 organisms" }[this.tool];
          this.toast(`Now click anywhere in the dish to ${what}. Choose “inspect” to go back.`, { kind: "tip", timeout: 4000 });
        }
      };
    });
    const control = (body) => this.client.post("/api/control", body).catch((e) => this.toast(e.message, { kind: "error" }));
    $("#btn-play").onclick = () => control({ action: "toggle" });
    $("#btn-step").onclick = () => control({ action: "step", value: 1 });
    $("#sel-speed").onchange = (e) => control({ action: "speed", value: Number(e.target.value) });
    $("#btn-settings").onclick = () => $("#settings").classList.toggle("hidden");
    $("#btn-reset").onclick = () => {
      const preset = $("#sel-preset").value;
      const seed = Number($("#inp-seed").value) || 0;
      control({ action: "reset", config: { preset, seed } }).then(() => this.toast(`New ${preset} world started (seed ${seed})`, { kind: "success" }));
    };
    $("#btn-pulse").onclick = () =>
      this.client.post("/api/nutrients", { amount: 2000 })
        .then(() => this.toast("Added 2,000 units of dissolved nutrients. Watch the algae bloom.", { kind: "success" }))
        .catch((e) => this.toast(e.message, { kind: "error" }));
    $("#btn-topview").onclick = () => this.stage.topView(this.dish.radius);
    $("#btn-snapshot").onclick = () => this.client.downloadSnapshot(); const shareBtn = document.createElement("button"); shareBtn.textContent = "Copy share link"; shareBtn.onclick = () => copyShareLink(this); document.querySelector("#btn-snapshot").after(shareBtn);
    $("#btn-browser-engine").onclick = () => {
      $("#connect-choice").classList.add("hidden");
      $("#connect-msg").textContent = "Starting the in-browser engine…";
      this.useClient(new WorkerClient());
    };
    $("#sel-color").onchange = async (e) => {
      const mode = e.target.value;
      this.organisms?.setColorMode(mode);
      if (this.info) buildLegend($("#legend-body"), this.info.cell_types, mode);
      if (mode === "strain") {
        try {
          const strains = await this.client.get("/api/strains");
          this.setStrains(strains);
          if (!strains.length) this.toast("No engineered strains yet. Make one in the Gene Lab and release it into the dish.", { kind: "tip" });
        } catch {
          /* ignore */
        }
      }
    };
    for (const layer of ["nutrients", "light", "pheromone"]) {
      $(`#ov-${layer}`).onchange = (e) => this.dish.show(layer, e.target.checked);
    }
    $("#legend-toggle").onclick = () => this.toggleLegend();
    // Help menu
    const menu = $("#help-menu");
    $("#btn-help").onclick = (e) => {
      e.stopPropagation();
      menu.classList.toggle("hidden");
    };
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".help-wrap")) menu.classList.add("hidden");
    });
    $$("#help-menu [data-help]").forEach((b) => {
      b.onclick = () => {
        menu.classList.add("hidden");
        const what = b.dataset.help;
        if (what === "welcome") showWelcome(this);
        else if (what === "tour") {
          this.setTab("ecosystem");
          this.startTour("ecosystem");
        } else if (what === "genelab-tour") {
          this.setTab("genelab");
          this.startTour("genelab");
        } else if (what === "shortcuts") showShortcuts();
        else if (what === "tips") {
          this.coach?.setEnabled(!this.coach.enabled);
          this.updateTipsLabel();
          this.toast(this.coach?.enabled ? "Tips are on." : "Tips are off. Turn them back on from this menu.", { kind: "tip" });
        }
      };
    });
    document.addEventListener("click", (ev) => {
      const close = ev.target.closest("[data-close]");
      if (!close) return;
      const id = close.dataset.close;
      if (id === "overlay") this.setTab("ecosystem");
      else $(`#${id}`).classList.add("hidden");
    });
    // Lab controls
    $("#lab-mode").onchange = () => this.openLab();
    $("#lab-preset").onchange = () => this.lab?.send({ cmd: "reset", preset: $("#lab-preset").value, mode: $("#lab-mode").value });
    $("#lab-reset").onclick = () => this.lab?.send({ cmd: "reset", preset: $("#lab-preset").value, mode: $("#lab-mode").value });
    $("#lab-play").onclick = () => {
      this.labPaused = !this.labPaused;
      this.lab?.send({ cmd: "pause", value: this.labPaused });
      setIcon($("#lab-play"), this.labPaused ? "play" : "pause");
    };
    $("#lab-speed").oninput = (e) => this.lab?.send({ cmd: "speed", value: Number(e.target.value) });
    for (const k of ["mu", "sigma"]) {
      $(`#lab-${k}`).oninput = (e) => {
        const v = Number(e.target.value);
        $(`#lab-${k}-v`).textContent = v.toFixed(k === "mu" ? 3 : 4);
        this.lab?.send({ cmd: "params", params: { [k]: v } });
      };
    }
    window.addEventListener("keydown", (ev) => {
      if (ev.target.closest("input, select, textarea") || this.tour?.active) return;
      if (modalOpen() && ev.key !== "Escape") return;
      if (ev.code === "Space") {
        ev.preventDefault();
        control({ action: "toggle" });
      } else if (ev.key === "Escape") {
        const dna = document.querySelector("#gl-dna");
        if (dna && !dna.classList.contains("hidden")) {
          dna.classList.add("hidden");
          return;
        }
        menu.classList.add("hidden");
        this.select(null);
        $("#settings").classList.add("hidden");
        if (this.tab !== "ecosystem" && this.tab !== "lab") this.setTab("ecosystem");
      } else if (/^[1-5]$/.test(ev.key)) {
        this.setTab(TABS[Number(ev.key) - 1]);
      } else if (ev.key === "t" || ev.key === "T") {
        this.stage.topView(this.dish.radius);
      } else if ((ev.key === "f" || ev.key === "F") && this.selectedId != null) {
        this.follow = !this.follow;
        this.followZoom = this.follow;
        if (this.inspector) this.inspector.follow = this.follow;
      } else if (ev.key === "h" || ev.key === "H") {
        menu.classList.toggle("hidden");
      } else if (ev.key === "?") {
        showShortcuts();
      }
    });
    window.addEventListener("resize", () => this.drawCharts());
    document.addEventListener("visibilitychange", () => !document.hidden && this.pollHistory());
  }
}
