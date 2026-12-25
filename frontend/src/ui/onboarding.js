// First-run welcome, guided tours, keyboard help and contextual tips.
import { icon } from "./icons.js";

const store = {
  get: (k) => {
    try {
      return localStorage.getItem(k);
    } catch {
      return null;
    }
  },
  set: (k, v) => {
    try {
      localStorage.setItem(k, v);
    } catch {
      /* private mode */
    }
  },
};
export const prefs = store;

// ------------------------------------------------------------------ modal
export function openModal(html, { wide = false, onClose = null } = {}) {
  const layer = document.getElementById("modal");
  layer.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
      <button class="modal-x close" aria-label="Close">${icon("close")}</button>${html}</div>`;
  layer.classList.remove("hidden");
  const close = () => {
    layer.classList.add("hidden");
    layer.innerHTML = "";
    document.removeEventListener("keydown", onKey);
    onClose?.();
  };
  const onKey = (e) => e.key === "Escape" && close();
  document.addEventListener("keydown", onKey);
  layer.querySelector(".modal-x").onclick = close;
  layer.onclick = (e) => e.target === layer && close();
  return { close, root: layer.querySelector(".modal") };
}

export const modalOpen = () => !document.getElementById("modal").classList.contains("hidden");

// ------------------------------------------------------------------ welcome
// Shown at once on a first visit, while the engine starts in the background. Picking a path that
// needs the engine queues it until the dish is live (app.choosePath).
export function showWelcome(app) {
  let unmountBoot = null;
  const { close, root } = openModal(`
    <div class="welcome">
      <div class="w-hero">
        <img src="./images/archetypes.jpg" alt="The six founding organisms, modelled in Blender" />
        <div class="w-title">
          <h1>Welcome to <span>Lifesynth Cell</span></h1>
          <p>A living digital petri dish. Cells evolve under the real rules of biology, and you can watch and experiment.</p>
        </div>
      </div>
      <div class="w-boot" aria-live="polite"></div>
      <div class="w-ideas">
        <div>${icon("flask")}<b>Real biology</b><span>Metabolism, photosynthesis, predation, ageing and inheritance follow published scientific laws.</span></div>
        <div>${icon("sparkle")}<b>Nothing is scripted</b><span>Each organism has genes and a tiny brain. New species and bigger bodies evolve on their own.</span></div>
        <div>${icon("target")}<b>You experiment</b><span>Feed the dish, change the climate, edit genes, and see what natural selection does.</span></div>
      </div>
      <h3 class="w-q">Where would you like to start?</h3>
      <div class="w-paths">
        <button data-path="tour" class="rec">${icon("route")}<b>Take the 1-minute tour</b><span>Recommended on a first visit</span></button>
        <button data-path="ecosystem">${icon("petri")}<b>Watch evolution</b><span>Explore the living dish</span></button>
        <button data-path="genelab">${icon("dna")}<b>Edit genes</b><span>Genome → metabolome → fitness</span></button>
        <button data-path="lab">${icon("grid")}<b>Patterns from rules</b><span>Lenia &amp; Game of Life</span></button>
        <button data-path="about">${icon("book")}<b>The science</b><span>Every rule, with references</span></button>
      </div>
      <label class="w-again"><input type="checkbox" id="w-hide" checked /> Don't show this again on start-up (it is always under the ? button)</label>
    </div>`, { wide: true, onClose: () => {
    unmountBoot?.();
    if (root.querySelector("#w-hide")?.checked !== false) store.set("ls.welcome", "seen");
  } });
  const slot = root.querySelector(".w-boot");
  if (app.boot && !app.live) unmountBoot = app.boot.mount(slot);
  else slot.remove();
  root.querySelectorAll("[data-path]").forEach((b) => {
    b.onclick = () => {
      if (root.querySelector("#w-hide").checked) store.set("ls.welcome", "seen");
      close();
      app.choosePath(b.dataset.path);
    };
  });
}

// ------------------------------------------------------------------ keyboard & mouse help
export function showShortcuts() {
  const row = (k, v) => `<tr><td>${k}</td><td>${v}</td></tr>`;
  openModal(`
    <h2>${icon("keyboard")} Keyboard &amp; mouse</h2>
    <div class="kb-grid">
      <table><tr><th colspan="2">In the dish</th></tr>
        ${row("<kbd>drag</kbd>", "rotate the view")}
        ${row("<kbd>right-drag</kbd>", "pan (move sideways)")}
        ${row("<kbd>scroll</kbd>", "zoom in and out")}
        ${row("<kbd>hover</kbd>", "identify an organism or food")}
        ${row("<kbd>click</kbd>", "inspect an organism, or use the selected tool")}
      </table>
      <table><tr><th colspan="2">Keys</th></tr>
        ${row("<kbd>Space</kbd>", "pause / resume time")}
        ${row("<kbd>1</kbd>–<kbd>5</kbd>", "switch section (Ecosystem, Gene Lab, CA Lab, Phylogeny, Biology)")}
        ${row("<kbd>T</kbd>", "top-down view")}
        ${row("<kbd>F</kbd>", "follow the selected organism with the camera")}
        ${row("<kbd>H</kbd>", "help menu")}
        ${row("<kbd>?</kbd>", "this page")}
        ${row("<kbd>Esc</kbd>", "close panels, tours and editors")}
      </table>
    </div>`);
}

// ------------------------------------------------------------------ guided tours
export const TOURS = {
  ecosystem: [
    { title: "This is the dish", text: "Every glowing blob is a living cell. Cells stuck together are one multicellular organism. Small green clusters are algae (food), and brown chunks are the remains of the dead. Drag to rotate, scroll to zoom." },
    { target: "#transport", title: "Control time", text: "Pause, step, or change the speed. Evolution needs many generations, so try 8× or 16× once you have looked around." },
    { target: "#narrator-card", title: "What's happening now", text: "A plain-language summary of the ecosystem, updated as it changes: time of day, booms and crashes, new records." },
    { target: "#cards", title: "Vital signs", text: "Population, number of species, total cells, food supply, the most advanced generation, and how multicellular life has become." },
    { target: "#chart-roles", title: "The food web over time", text: "Producers, plant-eaters, omnivores and predators. Predator–prey cycles show up here: predators peak just after their prey. Every chart has an ⓘ button explaining it." },
    { target: "#tools", title: "What a click does", text: "Inspect is selected now: click any organism to look inside it. You can also add food, or introduce new organisms, wherever you click in the dish." },
    { target: "#legend", title: "Legend", text: "What every colour means: the seven cell types, food, nutrients and light. Hover a row for the real biology behind it." },
    { target: "#events", title: "Evolution log", text: "Milestones appear here and as pop-up notes: new species, extinctions, record body sizes, the first successful hunt." },
    { target: "#tabs", title: "More labs", text: "Gene Lab: edit a cell's DNA and follow it from genes to proteins to metabolism. CA Lab: life-like patterns from simple rules. Phylogeny: the family tree. Biology: the science behind every rule." },
    { target: "#btn-help", title: "Help is always here", text: "Replay this tour, open the Gene Lab tour, see keyboard shortcuts, or turn tips on and off. Enjoy exploring!" },
  ],
  genelab: [
    { title: "The Gene Lab", text: "A virtual cell with 16 real-world genes. Change its DNA and follow the consequences through every layer of biology: genome → transcriptome (mRNA) → proteome (proteins) → metabolome (small molecules) → phenome (traits) → fitness." },
    { target: "#gl-steps", title: "Four steps", text: "1 · make a genetic change, 2 · choose conditions, 3 · read the layers, 4 · test fitness in the dish. Click a step to jump to its controls." },
    { target: "#gl-preset", title: "Start with a classic experiment", text: "Thirteen ready-made experiments, from deleting an essential gene to a silent mutation to engineering an 'oil strain'. Each comes with a short lesson." },
    { target: ".gl-genome", title: "Edit the genome", text: "For any gene: ✂ delete it, slide its promoter (more or less mRNA), knock it down with RNAi, remove a switch in its promoter, or open 🧬 to change its DNA letter by letter." },
    { target: "#gl-pert", title: "Change the conditions", text: "Switch off the light, starve the cell, add a drug… The time course shows how wild type and edited cells respond." },
    { target: "#gl-pipeline", title: "Every layer at a glance", text: "How many genes, proteins and metabolites changed, and how growth and survival were affected. Hover each box for a definition." },
    { target: "#gl-story", title: "What happened?", text: "A plain-language explanation of your experiment, layer by layer. Watch for cases where mRNA and protein disagree!" },
    { target: "#gl-net", title: "The network", text: "Transcription factors (top) switch genes on and off; enzymes (middle) run reactions between metabolites (bottom). Red = higher than normal, blue = lower." },
    { target: ".gl-right", title: "Data and ecology", text: "Omics bar charts, time courses, and finally Phenotype & ecology, where you can release your strain into the dish beside unmodified controls and watch natural selection decide." },
  ],
};

export class Tour {
  constructor(app, name) {
    this.app = app;
    this.name = name;
    this.steps = TOURS[name];
    this.layer = document.getElementById("tour-layer");
    this.i = 0;
    this.active = false;
    this.onKey = (e) => {
      if (!this.active) return;
      if (e.key === "Escape") this.end();
      else if (e.key === "ArrowRight" || e.key === "Enter") this.go(this.i + 1);
      else if (e.key === "ArrowLeft") this.go(this.i - 1);
    };
    this.onResize = () => this.active && this.render();
  }

  start() {
    this.active = true;
    this.layer.classList.remove("hidden");
    document.addEventListener("keydown", this.onKey, true);
    window.addEventListener("resize", this.onResize);
    this.go(0);
  }

  go(i) {
    if (i < 0) return;
    if (i >= this.steps.length) {
      this.end();
      return;
    }
    this.i = i;
    this.steps[i].before?.(this.app);
    this.render();
  }

  render() {
    const step = this.steps[this.i];
    let el = step.target ? document.querySelector(step.target) : null;
    if (el && (el.getClientRects().length === 0 || el.getBoundingClientRect().width === 0)) el = null;
    el?.scrollIntoView?.({ block: "nearest" }); // instant, so we measure the final position
    const r = el?.getBoundingClientRect();
    const last = this.i === this.steps.length - 1;
    const dots = this.steps.map((_, k) => `<i class="${k === this.i ? "on" : ""}"></i>`).join("");
    this.layer.innerHTML = `
      <div class="tour-spot ${r ? "" : "none"}"></div>
      <div class="tour-bubble" role="dialog" aria-live="polite">
        <div class="tb-top"><span class="tb-step">${this.i + 1} / ${this.steps.length}</span><button class="tb-skip">Skip tour</button></div>
        <h4>${step.title}</h4>
        <p>${step.text}</p>
        <div class="tb-foot"><div class="tb-dots">${dots}</div>
          <div>${this.i ? `<button class="tb-back">${icon("back")} Back</button>` : ""}
          <button class="primary tb-next">${last ? "Finish" : "Next"} ${last ? icon("check") : icon("arrow")}</button></div></div>
      </div>`;
    const spot = this.layer.querySelector(".tour-spot");
    const bubble = this.layer.querySelector(".tour-bubble");
    const pad = 6;
    if (r) {
      Object.assign(spot.style, {
        left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + 2 * pad}px`, height: `${r.height + 2 * pad}px`,
      });
    }
    const b = bubble.getBoundingClientRect();
    let left;
    let top;
    if (!r) {
      left = (window.innerWidth - b.width) / 2;
      top = (window.innerHeight - b.height) / 2;
    } else {
      const below = window.innerHeight - r.bottom;
      const right = window.innerWidth - r.right;
      if (below > b.height + 24) {
        top = r.bottom + 14;
        left = r.left + r.width / 2 - b.width / 2;
      } else if (r.top > b.height + 24) {
        top = r.top - b.height - 14;
        left = r.left + r.width / 2 - b.width / 2;
      } else if (right > b.width + 24) {
        left = r.right + 14;
        top = r.top + r.height / 2 - b.height / 2;
      } else {
        left = r.left - b.width - 14;
        top = r.top + r.height / 2 - b.height / 2;
      }
    }
    bubble.style.left = `${Math.max(10, Math.min(left, window.innerWidth - b.width - 10))}px`;
    bubble.style.top = `${Math.max(10, Math.min(top, window.innerHeight - b.height - 10))}px`;
    bubble.querySelector(".tb-next").onclick = () => this.go(this.i + 1);
    bubble.querySelector(".tb-back")?.addEventListener("click", () => this.go(this.i - 1));
    bubble.querySelector(".tb-skip").onclick = () => this.end();
    bubble.querySelector(".tb-next").focus({ preventScroll: true });
  }

  end() {
    this.active = false;
    this.layer.classList.add("hidden");
    this.layer.innerHTML = "";
    document.removeEventListener("keydown", this.onKey, true);
    window.removeEventListener("resize", this.onResize);
    store.set(`ls.tour.${this.name}`, "done");
    this.app.onTourEnd?.(this.name);
  }
}

// ------------------------------------------------------------------ contextual tips
const TIPS = [
  { id: "hover", when: (a, t) => a.tab === "ecosystem" && t > 10 && !a.everHovered,
    title: "Point at anything", text: "Hover over an organism or a speck of food to see what it is. Drag to rotate the dish, scroll to zoom." },
  { id: "inspect", when: (a, t) => a.tab === "ecosystem" && t > 30 && !a.everSelected,
    title: "Look inside a cell", text: "Click any organism to open its profile: genes, body plan and its brain working live." },
  { id: "speed", when: (a, t) => a.tab === "ecosystem" && t > 70 && a.header?.speed === 1 && !a.header?.readonly,
    title: "Evolution takes time", text: "At 1× a generation takes minutes. Speed up to watch new species and bigger bodies appear.",
    action: { label: "Speed up to 8×", run: (a) => a.setSpeed(8) } },
  { id: "struggling", when: (a) => a.tab === "ecosystem" && a.header && a.header.population < 25 && !a.header.readonly,
    title: "Life is struggling", text: "Help it: choose 'add algae' in the toolbar and click the dish to feed the survivors." },
  { id: "tree", when: (a) => a.tab === "ecosystem" && (a.header?.species_alive ?? 0) >= 9,
    title: "Evolution is branching", text: "Many species now share the dish. The Phylogeny tab shows how they descend from each other.",
    action: { label: "Show family tree", run: (a) => a.setTab("tree") } },
  { id: "genelab", when: (a, t) => a.tab === "ecosystem" && t > 160,
    title: "Go molecular", text: "In the Gene Lab you can edit a cell's DNA and follow the effect from mRNA and proteins to metabolism and fitness.",
    action: { label: "Open Gene Lab", run: (a) => a.setTab("genelab") } },
  { id: "family", when: (a, t) => a.tab === "ecosystem" && t > 260,
    title: "See family resemblance", text: "Set 'Colour by' to family (lineage): relatives share a colour, so you can watch lineages spread and vanish." },
];

export class Coach {
  constructor(app) {
    this.app = app;
    this.el = document.getElementById("coach");
    this.seen = new Set(JSON.parse(store.get("ls.tips.seen") || "[]"));
    this.enabled = store.get("ls.tips") !== "off";
    this.t0 = performance.now();
    this.visible = false;
    setInterval(() => this.check(), 3000);
  }

  setEnabled(on) {
    this.enabled = on;
    store.set("ls.tips", on ? "on" : "off");
    if (!on) this.hide();
  }

  check() {
    const a = this.app;
    if (!this.enabled || this.visible || a.tour?.active || modalOpen() || !a.header) return;
    const t = (performance.now() - this.t0) / 1000;
    const tip = TIPS.find((x) => !this.seen.has(x.id) && x.when(a, t));
    if (tip) this.show(tip);
  }

  show(tip) {
    this.visible = true;
    this.el.innerHTML = `<span class="c-ico">${icon("bulb")}</span>
      <div class="c-body"><b>${tip.title}</b><span>${tip.text}</span></div>
      <div class="c-act">${tip.action ? `<button class="primary" data-act>${tip.action.label}</button>` : ""}
        <button data-ok>Got it</button></div>
      <button class="c-off" data-off>Turn tips off</button>`;
    this.el.classList.remove("hidden");
    requestAnimationFrame(() => this.el.classList.add("in"));
    const done = () => {
      this.seen.add(tip.id);
      store.set("ls.tips.seen", JSON.stringify([...this.seen]));
      this.hide();
    };
    this.el.querySelector("[data-ok]").onclick = done;
    this.el.querySelector("[data-off]").onclick = () => {
      done();
      this.setEnabled(false);
      this.app.updateTipsLabel?.();
    };
    this.el.querySelector("[data-act]")?.addEventListener("click", () => {
      tip.action.run(this.app);
      done();
    });
    clearTimeout(this.timer);
    this.timer = setTimeout(done, 24000);
  }

  hide() {
    clearTimeout(this.timer);
    this.el.classList.remove("in");
    setTimeout(() => {
      this.el.classList.add("hidden");
      this.visible = false;
    }, 250);
  }
}
