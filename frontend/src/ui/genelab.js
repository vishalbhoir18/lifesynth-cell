// Gene Lab: edit a virtual cell's genome and follow the effect through
// genome -> transcriptome -> proteome -> metabolome -> phenome -> ecology.
import { drawChart } from "./charts.js";
import { icon } from "./icons.js";
import { geneLabStory } from "./narrator.js";
import { prefs } from "./onboarding.js";
import { toast } from "./toast.js";

const GLOSSARY = {
  Genome: "The DNA: every gene plus the switches (promoters) that control when it is read.",
  Transcriptome: "All the mRNA in the cell: which genes are being read, and how strongly, right now.",
  Proteome: "All the proteins: the cell's machines (enzymes, transporters, ribosomes, regulators).",
  Metabolome: "All the small molecules: sugar, ATP (energy), amino acids, lipids, toxic ROS.",
  Phenome: "Whole-cell traits that emerge from everything above: growth rate, energy, stress, motility.",
  Ecology: "How the strain does in the dish, competing against its unmodified relatives.",
};
const STEPS = [
  ["Make a genetic change", "Pick an experiment, or edit any gene on the left", ".gl-genome"],
  ["Choose the conditions", "Light, food, starvation, drugs…", ".gl-controls"],
  ["Read the layers", "What happened, the network, omics bars and time course", ".gl-center"],
  ["Test fitness in the dish", "Release the strain next to unmodified controls", ".gl-right"],
];

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const fmt = (v, d = 3) => (v == null ? "–" : Math.abs(v) >= 1000 ? v.toFixed(0) : Number(v).toPrecision(d));
const fcColor = (fc) => {
  const t = Math.max(-1, Math.min(1, (fc ?? 0) / 3));
  if (t >= 0) return `rgb(${Math.round(40 + 215 * t)},${Math.round(60 + 30 * (1 - t))},${Math.round(70 + 20 * (1 - t))})`;
  return `rgb(${Math.round(40 + 20 * (1 + t))},${Math.round(90 + 60 * -t)},${Math.round(90 + 165 * -t)})`;
};
const BASES = "ACGT";

// Network map coordinates (viewBox 600 x 430).
const POS = {
  litR: [70, 46], ntrR: [180, 46], crp: [300, 46], relA: [420, 46], oxyR: [530, 46],
  lhcA: [50, 170], rbcL: [125, 170], gapA: [200, 170], amtB: [275, 170], glnA: [350, 170], rpsL: [425, 170],
  sodA: [530, 170], accA: [150, 255], lipA: [230, 255], fliC: [380, 255], ctsB: [455, 255],
  N: [90, 370], C: [190, 370], ATP: [290, 370], AA: [390, 370], LIP: [470, 370], ROS: [545, 370],
};
const SENSES = { litR: "light", ntrR: "N ↓", crp: "sugar ↓", relA: "amino acids ↓", oxyR: "ROS ↑" };
const METABOLIC_EDGES = [
  ["rbcL", "C", "fixation"], ["gapA", "ATP", "respiration"], ["amtB", "N", "uptake"], ["glnA", "AA", "aa_synthesis"],
  ["AA", "rpsL", "translation"], ["accA", "LIP", "lipogenesis"], ["lipA", "C", "lipolysis"], ["sodA", "ROS", "detox"],
  ["ATP", "fliC", "motility"], ["ctsB", "AA", "digestion"], ["lhcA", "ROS", "ros_production"],
];
const TIME_CHARTS = [
  ["phenome:growth_rate", "Growth rate (1/min)"], ["metabolite:ATP", "ATP"], ["metabolite:ROS", "ROS"],
  ["metabolite:AA", "Amino acids"], ["metabolite:C", "Sugar"], ["metabolite:LIP", "Lipid store"],
];

export class GeneLab {
  constructor(root, app) {
    this.root = root;
    this.app = app;
    this.info = null;
    this.edits = { genes: {} };
    this.env = null;
    this.perturbation = "none";
    this.dose = 3;
    this.selected = "sodA";
    this.view = "omics";
    this.result = null;
    this.running = false;
    this.queued = false;
    this.lesson = "";
    this.lastRelease = null;
  }

  get client() {
    return this.app.client;
  }

  async open() {
    if (!this.info) {
      this.root.innerHTML = `<div class="gl-loading"><div class="logo big"><span></span></div>Loading the virtual cell…</div>`;
      try {
        this.info = await this.client.get("/api/vcell/info");
      } catch (err) {
        this.root.innerHTML = `<p class="muted">Could not load the Gene Lab: ${esc(err.message)}</p>`;
        return;
      }
      this.env = { ...this.info.environment };
      this.build();
      this.applyPreset("wild_type");
      if (prefs.get("ls.tour.genelab") !== "done" && !this.app.tour?.active) {
        setTimeout(() => {
          if (this.app.tour?.active || this.app.tab !== "genelab") return;
          toast("New to the Gene Lab? A one-minute tour shows how to edit genes and read the results.", {
            kind: "tip", title: "Welcome to the Gene Lab", timeout: 12000,
            action: { label: "Show me", run: () => this.app.startTour("genelab") },
          });
        }, 1200);
      }
    }
    this.refreshStrains();
  }

  // ------------------------------------------------------------------ layout
  build() {
    const info = this.info;
    const presets = info.presets.map((p) => `<option value="${p.key}">${esc(p.name)}</option>`).join("");
    const perts = info.perturbations.map((p) => `<option value="${p.key}">${esc(p.label)}</option>`).join("");
    const envSlider = (k, label, min, max, step, tip) =>
      `<label data-tip="${tip}">${label} <input type="range" data-env="${k}" min="${min}" max="${max}" step="${step}" value="${this.env[k]}"/><output data-env-out="${k}">${this.env[k]}</output></label>`;
    this.root.innerHTML = `
      <button class="close" data-close="overlay" aria-label="Close" data-tip="Back to the dish (Esc)">${icon("close")}</button>
      <div class="gl">
        <div class="gl-head">
          <div>
            <h2>${icon("dna")} Gene Lab <small>systems biology of a virtual cell</small></h2>
            <p class="sub">Change a gene and follow the consequences through every layer of the cell. Then release your
              strain into the dish and let natural selection judge it.</p>
          </div>
          <div class="gl-pipeline" id="gl-pipeline"></div>
        </div>
        <ol class="gl-steps" id="gl-steps">${STEPS.map(([t, s], i) => `<li data-step="${i}" data-tip="${s}"><span class="n">${i + 1}</span><span><b>${t}</b><small>${s}</small></span></li>`).join("")}</ol>
        <div class="gl-controls">
          <label data-tip="Ready-made classic experiments, each with a short lesson">${icon("flask")} Experiment <select id="gl-preset">${presets}</select></label>
          <label data-tip="An event applied 40 minutes into the time course, to see how the cells respond">Then apply <select id="gl-pert">${perts}</select></label>
          <label id="gl-dose-wrap" data-tip="Drug dose: higher means stronger inhibition">dose <input type="range" id="gl-dose" min="0" max="20" step="0.5" value="3"/><output id="gl-dose-out">3</output></label>
          ${envSlider("light", "light", 0, 2, 0.05, "Light intensity (energy for photosynthesis)")}
          ${envSlider("nutrients", "nutrients", 0, 3, 0.05, "Dissolved nutrients outside the cell (needed to make amino acids)")}
          ${envSlider("food", "food", 0, 2, 0.05, "Food particles the cell can engulf and digest")}
          ${envSlider("temperature", "°C", 5, 40, 1, "Temperature: every enzyme speeds up about 2× per 10 °C (Q10)")}
          <button id="gl-reset" data-tip="Remove all edits and go back to the unmodified cell">${icon("restart")} wild type</button>
          <button id="gl-csv" data-tip="Download every table and time series for your own analysis (CSV)">${icon("download")} CSV</button>
          <span id="gl-busy" class="busy"></span>
        </div>
        <div class="gl-lesson" id="gl-lesson"></div>
        <div class="gl-grid">
          <section class="gl-col gl-genome">
            <h3>Genome <small>change any gene</small><button class="info" data-tip="For each gene: ✂ KO deletes it; 'prom' turns transcription up or down; RNAi destroys its mRNA faster; the 🧬 button opens its DNA; '±' chips are switches (binding sites) in its promoter: click one to delete it."><i data-icon="info"></i></button></h3>
            <div id="gl-genes"></div>
          </section>
          <section class="gl-col gl-center">
            <div class="gl-story" id="gl-story"></div>
            <h3>Network <small>red = more than normal, blue = less</small><button class="info" data-tip="Top: transcription factors, which sense the cell's state and switch genes on (green arrows) or off (red bars). Middle: enzymes and other proteins. Bottom: metabolites. Grey lines are reactions; thicker = faster. Click a gene to select it."><i data-icon="info"></i></button></h3>
            <svg id="gl-net" viewBox="0 0 600 430" width="100%" role="img" aria-label="Gene regulatory and metabolic network"></svg>
            <div class="gl-legend">
              <span><i class="act"></i>switches on</span><span><i class="rep"></i>switches off</span>
              <span><i class="met"></i>reaction (width = rate)</span><span>✕ deleted gene</span>
              <span class="scale"><i class="down"></i>less · normal · more<i class="up"></i></span>
            </div>
            <div id="gl-report" class="gl-report"></div>
          </section>
          <section class="gl-col gl-right">
            <nav class="gl-tabs">
              <button data-view="omics" class="active" data-tip="How every gene, protein, metabolite and reaction changed">Omics</button>
              <button data-view="time" data-tip="How wild-type and edited cells respond over time to the event you chose">Time course</button>
              <button data-view="eco" data-tip="Whole-cell traits, and releasing the strain into the dish">Phenotype &amp; ecology</button>
            </nav>
            <div id="gl-view"></div>
          </section>
        </div>
        <div id="gl-dna" class="gl-dna hidden"></div>
      </div>`;
    this.root.querySelectorAll("i[data-icon]").forEach((el) => (el.outerHTML = icon(el.dataset.icon)));
    this.root.querySelectorAll("#gl-steps [data-step]").forEach((li) => {
      li.onclick = () => {
        const [, , target] = STEPS[Number(li.dataset.step)];
        const el = this.root.querySelector(target);
        if (Number(li.dataset.step) === 3) {
          this.root.querySelector('.gl-tabs [data-view="eco"]').click();
        }
        el?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        el?.classList.add("flash");
        setTimeout(() => el?.classList.remove("flash"), 1200);
      };
    });
    const $ = (s) => this.root.querySelector(s);
    $("#gl-preset").onchange = (e) => this.applyPreset(e.target.value);
    this.root.addEventListener("input", (e) => {
      // Any manual edit means the preset's lesson no longer describes what is on screen.
      if (e.target.closest(".gl-genome")) this.lesson = "";
    });
    $("#gl-pert").onchange = (e) => {
      this.perturbation = e.target.value;
      this.updateDoseVisibility();
      this.schedule();
    };
    $("#gl-dose").oninput = (e) => {
      this.dose = Number(e.target.value);
      $("#gl-dose-out").textContent = this.dose;
      this.schedule();
    };
    this.root.querySelectorAll("[data-env]").forEach((el) => {
      el.oninput = () => {
        this.env[el.dataset.env] = Number(el.value);
        this.root.querySelector(`[data-env-out="${el.dataset.env}"]`).textContent = el.value;
        this.schedule();
      };
    });
    $("#gl-reset").onclick = () => this.applyPreset("wild_type");
    $("#gl-csv").onclick = () => this.exportCsv();
    this.root.querySelectorAll(".gl-tabs button").forEach((b) => {
      b.onclick = () => {
        this.view = b.dataset.view;
        this.root.querySelectorAll(".gl-tabs button").forEach((x) => x.classList.toggle("active", x === b));
        this.renderView();
      };
    });
    this.updateDoseVisibility();
  }

  updateDoseVisibility() {
    this.root.querySelector("#gl-dose-wrap").classList.toggle("hidden", !this.perturbation.startsWith("drug"));
  }

  applyPreset(key) {
    const p = this.info.presets.find((x) => x.key === key) || this.info.presets[0];
    this.edits = JSON.parse(JSON.stringify(p.edits));
    this.perturbation = p.perturbation;
    this.lesson = p.lesson;
    this.root.querySelector("#gl-preset").value = p.key;
    this.root.querySelector("#gl-pert").value = p.perturbation;
    const firstGene = Object.keys(this.edits.genes)[0];
    if (firstGene) this.selected = firstGene;
    this.updateDoseVisibility();
    this.renderGenes();
    this.schedule(0);
  }

  geneEdit(key, create = false) {
    if (!this.edits.genes[key] && create) this.edits.genes[key] = {};
    return this.edits.genes[key] || {};
  }

  cleanEdits() {
    for (const [k, e] of Object.entries(this.edits.genes)) {
      if (e.promoter === 1) delete e.promoter;
      if (e.rnai === 1) delete e.rnai;
      if (!e.knockout) delete e.knockout;
      if (e.sequence && e.sequence === this.gene(k).sequence) delete e.sequence;
      if (e.remove_sites && !e.remove_sites.length) delete e.remove_sites;
      if (!Object.keys(e).length) delete this.edits.genes[k];
    }
  }

  gene(key) {
    return this.info.genes.find((g) => g.key === key);
  }

  // ------------------------------------------------------------------ simulation
  schedule(delay = 350) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.run(), delay);
  }

  async run() {
    if (this.running) {
      this.queued = true;
      return;
    }
    this.running = true;
    this.cleanEdits();
    const busy = this.root.querySelector("#gl-busy");
    busy.innerHTML = `<span class="spinner"></span>simulating the cell…`;
    this.root.querySelector(".gl")?.classList.add("computing");
    try {
      this.result = await this.client.post("/api/vcell/simulate", {
        edits: this.edits, environment: this.env, perturbation: this.perturbation, dose: this.dose,
        duration: 300, at: 40,
      });
      busy.textContent = "";
      this.render();
    } catch (err) {
      busy.textContent = `⚠ ${err.message}`;
    } finally {
      this.root.querySelector(".gl")?.classList.remove("computing");
      this.running = false;
      if (this.queued) {
        this.queued = false;
        this.run();
      }
    }
  }

  render() {
    this.renderPipeline();
    this.renderStory();
    this.renderGenes();
    this.renderNetwork();
    this.renderReport();
    this.renderView();
    this.updateSteps();
    if (!this.root.querySelector("#gl-dna").classList.contains("hidden")) this.renderDna();
  }

  renderStory() {
    const rows = geneLabStory(this.result, this.info);
    this.root.querySelector("#gl-story").innerHTML = `<h3>${icon("sparkle")} What happened?</h3>
      <dl>${rows.map(([layer, text]) => `<dt data-tip="${esc(GLOSSARY[layer] || "")}">${layer}</dt><dd>${text}</dd>`).join("")}</dl>`;
  }

  updateSteps() {
    const r = this.result;
    const done = [
      r.mutations.length > 0,
      this.perturbation !== "none" || JSON.stringify(this.env) !== JSON.stringify(this.info.environment),
      r.mutations.length > 0,
      !!this.lastRelease,
    ];
    const current = done.findIndex((d) => !d);
    this.root.querySelectorAll("#gl-steps [data-step]").forEach((li, i) => {
      li.classList.toggle("done", done[i]);
      li.classList.toggle("current", i === current);
    });
  }

  // ------------------------------------------------------------------ pipeline header
  renderPipeline() {
    const r = this.result;
    const count = (layer) => Object.values(r.log2fc[layer]).filter((v) => Math.abs(v) >= 1).length;
    const ph = r.mutant.before.phenome;
    const growth = ph.growth_rate / Math.max(r.wild_type.before.phenome.growth_rate, 1e-9);
    const eco = r.ecology;
    const steps = [
      ["Genome", `${r.mutations.length} edit${r.mutations.length === 1 ? "" : "s"}`, "DNA"],
      ["Transcriptome", `${count("transcriptome")} genes ≥2-fold`, "mRNA"],
      ["Proteome", `${count("proteome")} proteins ≥2-fold`, "protein"],
      ["Metabolome", `${count("metabolome")} metabolites ≥2-fold`, "metabolites"],
      ["Phenome", `growth ×${growth.toFixed(2)}`, "cell traits"],
      ["Ecology", eco.viable ? "viable" : "not viable", "fitness"],
    ];
    this.root.querySelector("#gl-pipeline").innerHTML = steps
      .map(([name, value, sub], i) => `${i ? '<span class="arrow">→</span>' : ""}<div class="step" data-tip="${esc(GLOSSARY[name])}"><b>${name}</b><span>${value}</span><small>${sub}</small></div>`)
      .join("");
  }

  // ------------------------------------------------------------------ genome column
  renderGenes() {
    const host = this.root.querySelector("#gl-genes");
    if (!host) return;
    const r = this.result;
    const modules = {};
    for (const g of this.info.genes) (modules[g.module] ||= []).push(g);
    const scroll = host.scrollTop;
    host.innerHTML = Object.entries(modules)
      .map(([mod, genes]) => `<div class="gl-module"><h4>${esc(mod)}</h4>${genes.map((g) => this.geneRow(g, r)).join("")}</div>`)
      .join("");
    host.scrollTop = scroll;
    host.querySelectorAll(".gene").forEach((row) => {
      const key = row.dataset.gene;
      row.querySelector(".gname").onclick = () => this.select(key);
      row.querySelector(".ko").onclick = () => {
        const e = this.geneEdit(key, true);
        e.knockout = !e.knockout;
        this.select(key, false);
        this.renderGenes();
        this.schedule(0);
      };
      row.querySelector(".dna").onclick = () => this.openDna(key);
      const prom = row.querySelector(".prom");
      prom.oninput = () => {
        const v = Math.round(2 ** Number(prom.value) * 100) / 100;
        this.geneEdit(key, true).promoter = v;
        row.querySelector(".prom-out").textContent = `×${v}`;
        this.select(key, false);
        this.schedule();
      };
      const rnai = row.querySelector(".rnai");
      rnai.oninput = () => {
        const v = Math.round(2 ** -Number(rnai.value) * 1000) / 1000;
        this.geneEdit(key, true).rnai = v;
        row.querySelector(".rnai-out").textContent = v === 1 ? "off" : `×${v}`;
        this.select(key, false);
        this.schedule();
      };
      row.querySelectorAll("[data-site]").forEach((chip) => {
        chip.onclick = () => {
          const e = this.geneEdit(key, true);
          const sites = new Set(e.remove_sites || []);
          sites.has(chip.dataset.site) ? sites.delete(chip.dataset.site) : sites.add(chip.dataset.site);
          e.remove_sites = [...sites];
          this.select(key, false);
          this.renderGenes();
          this.schedule(0);
        };
      });
    });
  }

  geneRow(g, r) {
    const e = this.edits.genes[g.key] || {};
    const edited = Object.keys(e).length > 0;
    const fc = r?.log2fc.proteome[g.key];
    const prom = e.promoter ?? 1;
    const rnai = e.rnai ?? 1;
    const sites = g.regulators
      .map((s) => {
        const removed = (e.remove_sites || []).includes(s.regulator);
        const tip = removed
          ? `The ${s.regulator} binding site has been deleted (a cis-regulatory mutation). Click to restore it.`
          : `${s.regulator} ${s.sign > 0 ? "switches this gene on" : "switches this gene off"} through this site. Click to delete the site.`;
        return `<button class="site ${removed ? "off" : ""} ${s.sign > 0 ? "plus" : "minus"}" data-site="${s.regulator}" data-tip="${esc(tip)}">${s.sign > 0 ? "+" : "−"}${s.regulator}</button>`;
      })
      .join("");
    const fcTip = fc == null ? "" : `Protein level vs wild type: ${fc > 0 ? "+" : ""}${fc.toFixed(2)} log₂ (×${(2 ** fc).toPrecision(2)})`;
    return `
      <div class="gene ${edited ? "edited" : ""} ${this.selected === g.key ? "selected" : ""} ${e.knockout ? "ko-on" : ""}" data-gene="${g.key}">
        <div class="gene-top">
          <button class="gname" data-tip="${esc(`${g.role}. Real-world analogue: ${g.analog}. Click to select it in the charts.`)}"><b>${g.key}</b> <span>${esc(g.product)}</span></button>
          <span class="fc" style="background:${fcColor(fc)}" data-tip="${esc(fcTip)}">${fc == null ? "" : (fc > 0 ? "+" : "") + fc.toFixed(1)}</span>
        </div>
        <div class="gene-ctl">
          <button class="ko ${e.knockout ? "active" : ""}" data-tip="${e.knockout ? "Restore the gene" : "Knock out: delete this gene from the genome"}">${icon("scissors")} KO</button>
          <label data-tip="Promoter strength: how often the gene is transcribed into mRNA (×0.125 to ×10)">prom <input class="prom" type="range" min="-3" max="3.3" step="0.1" value="${Math.log2(prom)}" ${e.knockout ? "disabled" : ""}/><output class="prom-out">×${prom}</output></label>
          <label data-tip="RNA interference: destroys this gene's mRNA faster, which knocks it down without deleting it">RNAi <input class="rnai" type="range" min="0" max="4.3" step="0.1" value="${-Math.log2(rnai)}" ${e.knockout ? "disabled" : ""}/><output class="rnai-out">${rnai === 1 ? "off" : `×${rnai}`}</output></label>
          <button class="dna ${e.sequence ? "active" : ""}" data-tip="Open the DNA editor: change single letters (point mutations), delete or insert bases">${icon("dna")}</button>
        </div>
        ${sites ? `<div class="sites"><span data-tip="Binding sites for transcription factors in this gene's promoter">switches:</span> ${sites}</div>` : ""}
      </div>`;
  }

  select(key, rerender = true) {
    this.selected = key;
    this.root.querySelectorAll(".gene").forEach((row) => row.classList.toggle("selected", row.dataset.gene === key));
    if (rerender && this.result) {
      this.renderNetwork();
      this.renderView();
    }
  }

  // ------------------------------------------------------------------ network map
  renderNetwork() {
    const svg = this.root.querySelector("#gl-net");
    const r = this.result;
    if (!svg || !r) return;
    const fcP = r.log2fc.proteome;
    const fcM = r.log2fc.metabolome;
    const fcF = r.log2fc.fluxes;
    const mutF = r.mutant.before.fluxes;
    let edges = "";
    // regulatory edges
    for (const g of this.info.genes) {
      for (const s of g.regulators) {
        const [x1, y1] = POS[s.regulator];
        const [x2, y2] = POS[g.key];
        const removed = (this.edits.genes[g.key]?.remove_sites || []).includes(s.regulator);
        if (s.regulator === g.key) {
          edges += `<path d="M ${x1 - 14} ${y1 - 16} c -26 -26 30 -26 16 -4" class="reg ${s.sign > 0 ? "act" : "rep"} ${removed ? "cut" : ""}" marker-end="url(#${s.sign > 0 ? "ah" : "bar"})"/>`;
          continue;
        }
        const mx = (x1 + x2) / 2 + (x2 - x1) * 0.08;
        edges += `<path d="M ${x1} ${y1 + 20} Q ${mx} ${(y1 + y2) / 2} ${x2} ${y2 - 22}" class="reg ${s.sign > 0 ? "act" : "rep"} ${removed ? "cut" : ""}" marker-end="url(#${s.sign > 0 ? "ah" : "bar"})"/>`;
      }
    }
    // metabolic edges
    const maxF = Math.max(...METABOLIC_EDGES.map(([, , f]) => mutF[f] || 0), 1e-6);
    for (const [a, b, f] of METABOLIC_EDGES) {
      const [x1, y1] = POS[a];
      const [x2, y2] = POS[b];
      const w = 0.8 + 5 * Math.sqrt((mutF[f] || 0) / maxF);
      edges += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="met" stroke="${fcColor(fcF[f])}" stroke-width="${w.toFixed(2)}"><title>${f}: ${fmt(mutF[f])} (log2FC ${fmt(fcF[f], 2)})</title></line>`;
    }
    let nodes = "";
    for (const g of this.info.genes) {
      const [x, y] = POS[g.key];
      const e = this.edits.genes[g.key] || {};
      const isReg = g.module === "Regulation";
      const wt = r.wild_type.before.proteome[g.key];
      const mu = r.mutant.before.proteome[g.key];
      nodes += `<g class="node ${this.selected === g.key ? "sel" : ""} ${Object.keys(e).length ? "edited" : ""}" data-gene="${g.key}">
        ${isReg ? `<rect x="${x - 26}" y="${y - 17}" width="52" height="34" rx="8" fill="${fcColor(fcP[g.key])}"/>` : `<circle cx="${x}" cy="${y}" r="22" fill="${fcColor(fcP[g.key])}"/>`}
        <text x="${x}" y="${y + 4}" text-anchor="middle">${g.key}</text>
        ${e.knockout ? `<text x="${x}" y="${y + 6}" class="x" text-anchor="middle">✕</text>` : ""}
        ${isReg ? `<text x="${x}" y="${y + 30}" class="sense" text-anchor="middle">senses ${SENSES[g.key]}</text>` : ""}
        <title>${g.key}: ${g.product}\nprotein WT ${fmt(wt)} → edited ${fmt(mu)}</title>
      </g>`;
    }
    for (const m of this.info.metabolites) {
      const [x, y] = POS[m.key];
      const wt = r.wild_type.before.metabolome[m.key];
      const mu = r.mutant.before.metabolome[m.key];
      nodes += `<g class="node metab"><polygon points="${x - 24},${y} ${x - 12},${y - 18} ${x + 12},${y - 18} ${x + 24},${y} ${x + 12},${y + 18} ${x - 12},${y + 18}" fill="${fcColor(fcM[m.key])}"/>
        <text x="${x}" y="${y + 4}" text-anchor="middle">${m.key}</text><title>${m.name}: WT ${fmt(wt)} → edited ${fmt(mu)}</title></g>`;
    }
    svg.innerHTML = `<defs>
        <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#5fd16b"/></marker>
        <marker id="bar" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M5,0 L5,10" stroke="#ff6f6f" stroke-width="3"/></marker>
      </defs>
      <text x="8" y="14" class="band">transcription factors</text>
      <text x="8" y="140" class="band">enzymes & structural proteins</text>
      <text x="8" y="338" class="band">metabolites</text>
      ${edges}${nodes}`;
    svg.querySelectorAll(".node[data-gene]").forEach((n) => (n.onclick = () => this.select(n.dataset.gene)));
  }

  renderReport() {
    const host = this.root.querySelector("#gl-report");
    const r = this.result;
    const muts = r.mutations.length
      ? `<ul>${r.mutations.map((m) => `<li><b>${m.gene}</b> <span class="tag">${esc(m.type)}</span> ${m.dna ? `<code>${esc(m.dna)}</code> <code>${esc(m.protein)}</code>` : ""} — ${esc(m.effect)}</li>`).join("")}</ul>`
      : `<p class="muted">No edits: this is the wild type. Knock out a gene, move a promoter slider or open the 🧬 DNA editor.</p>`;
    host.innerHTML = `<h4>Genotype</h4>${muts}<p class="muted small">Perturbation: ${esc(r.perturbation.label)} at t = ${r.perturbation.at} min.</p>`;
    this.root.querySelector("#gl-lesson").innerHTML = this.lesson ? `💡 ${esc(this.lesson)}` : "";
  }

  // ------------------------------------------------------------------ right column views
  renderView() {
    const host = this.root.querySelector("#gl-view");
    if (!host || !this.result) return;
    if (this.view === "omics") this.renderOmics(host);
    else if (this.view === "time") this.renderTime(host);
    else this.renderEco(host);
  }

  renderOmics(host) {
    const r = this.result;
    const bars = (title, layer, keys, wt, mu, note) => `
      <div class="omics"><h3>${title} <small>${note}</small></h3>
        ${keys.map((k) => {
          const fc = r.log2fc[layer][k] ?? 0;
          const w = Math.min(Math.abs(fc), 4) / 4 * 50;
          return `<div class="fcrow ${k === this.selected ? "sel" : ""}" title="WT ${fmt(wt[k])} → edited ${fmt(mu[k])}">
            <span class="k">${k}</span>
            <span class="track"><i style="${fc >= 0 ? `left:50%` : `right:50%`};width:${w}%;background:${fcColor(fc)}"></i></span>
            <span class="v">${fc > 0 ? "+" : ""}${fc.toFixed(2)}</span></div>`;
        }).join("")}
      </div>`;
    const genes = this.info.genes.map((g) => g.key);
    const mets = this.info.metabolites.map((m) => m.key);
    const flx = this.info.fluxes.map((f) => f.key);
    const W = r.wild_type.before;
    const M = r.mutant.before;
    host.innerHTML = `<p class="muted small">Steady state before the perturbation. Bars are log₂ fold change, edited vs wild type (±4 max).</p>
      <div class="omics-grid">
        ${bars("Transcriptome", "transcriptome", genes, W.transcriptome, M.transcriptome, "mRNA")}
        ${bars("Proteome", "proteome", genes, W.proteome, M.proteome, "protein")}
        ${bars("Metabolome", "metabolome", mets, W.metabolome, M.metabolome, "pools")}
        ${bars("Fluxome", "fluxes", flx, W.fluxes, M.fluxes, "reaction rates")}
      </div>`;
  }

  renderTime(host) {
    const r = this.result;
    const g = this.selected;
    const charts = [...TIME_CHARTS, [`mRNA:${g}`, `${g} mRNA`], [`protein:${g}`, `${g} protein`]];
    host.innerHTML = `<p class="muted small">${esc(r.perturbation.label)} at t = ${r.perturbation.at} min. Dashed = wild type, solid = edited. Click a gene to change the last two charts.</p>
      <div class="tc-grid">${charts.map(([k, label], i) => `<div class="tc"><h4>${esc(label)}</h4><canvas class="chart small" data-i="${i}"></canvas></div>`).join("")}</div>`;
    const t = r.t;
    charts.forEach(([k], i) => {
      const canvas = host.querySelector(`canvas[data-i="${i}"]`);
      drawChart(canvas, t, [
        { name: "wild type", color: "#9fb4ba", values: r.wild_type.series[k], dash: true },
        { name: "edited", color: "#ff6fa3", values: r.mutant.series[k] },
      ], { xLabel: (x) => `${Math.round(x)} min` });
    });
  }

  renderEco(host) {
    const r = this.result;
    const W = r.wild_type.before.phenome;
    const M = r.mutant.before.phenome;
    const WA = r.wild_type.after.phenome;
    const MA = r.mutant.after.phenome;
    const rows = [
      ["Growth rate (1/min)", "growth_rate"], ["Doubling time (min)", "doubling_time"], ["Energy charge", "energy_charge"],
      ["ROS", "ros"], ["Lipid store", "lipid_store"], ["Ribosome fraction", "ribosome_fraction"], ["Motility", "motility"],
    ];
    const mult = r.ecology.multipliers;
    const names = {
      photosynthesis: "Photosynthesis", digestion: "Digestion", motility: "Swimming", storage: "Energy storage",
      growth: "Growth & reproduction speed", stress: "ROS in bright light (×, damage if > 1)",
    };
    const archetypes = this.app.info?.presets?.archetypes ?? [];
    host.innerHTML = `
      <h3>Phenome <small>whole-cell traits</small></h3>
      <table class="pheno"><tr><th></th><th>WT</th><th>edited</th><th>after perturbation (WT → edited)</th></tr>
        ${rows.map(([label, k]) => `<tr><td>${label}</td><td>${fmt(W[k])}</td><td>${fmt(M[k])}</td><td>${fmt(WA[k])} → ${fmt(MA[k])}</td></tr>`).join("")}
        <tr><td>Viable</td><td>${W.viable ? "yes" : "no"}</td><td>${M.viable ? "yes" : "no"}</td><td>${WA.viable ? "yes" : "no"} → ${MA.viable ? "yes" : "no"}</td></tr>
      </table>
      <h3>From molecules to ecology <small>multipliers applied to the organism in the dish</small></h3>
      <div class="eco">${Object.entries(mult).map(([k, v]) => {
        const fc = Math.log2(Math.max(v, 1e-3));
        const bad = k === "stress" ? v > 1.05 : v < 0.95;
        const good = k !== "stress" && v > 1.05;
        return `<div class="fcrow"><span class="k wide">${names[k]}</span><span class="track"><i style="${fc >= 0 ? "left:50%" : "right:50%"};width:${Math.min(Math.abs(fc), 4) / 4 * 50}%;background:${bad ? "#ff6f6f" : good ? "#5fd16b" : "#7f9ba3"}"></i></span><span class="v">×${fmt(v, 3)}</span></div>`;
      }).join("")}</div>
      <div class="release">
        <h3>Competition assay <small>release the strain with unmodified controls</small></h3>
        <div class="group">
          <label>organism <select id="gl-arch">${archetypes.map((a) => `<option value="${a.key}">${esc(a.name)}</option>`).join("")}</select></label>
          <label>count <input id="gl-count" type="number" min="1" max="40" value="10"/></label>
          <button id="gl-release" class="primary" data-tip="${r.ecology.viable ? "Spawn the engineered organisms and the same number of unmodified controls at the same spot" : "This genotype is not viable, so it will not last long in the dish (which can itself be instructive)"}">${icon("seed")} Release into the dish</button>
          <button id="gl-watch" data-tip="Go to the dish with engineered organisms glowing pink and controls cyan">${icon("eye")} watch in the dish</button>
        </div>
        <canvas class="chart" id="gl-comp"></canvas>
        <p class="muted small" id="gl-comp-note">Release a strain to track it against its unmodified controls. Relative fitness is the difference in log growth.</p>
      </div>`;
    host.querySelector("#gl-release").onclick = () => this.release();
    host.querySelector("#gl-watch").onclick = () => {
      const sel = document.querySelector("#sel-color");
      sel.value = "strain";
      sel.dispatchEvent(new Event("change"));
      this.app.setTab("ecosystem");
    };
    this.drawCompetition();
  }

  // ------------------------------------------------------------------ release & competition
  async release() {
    const arch = this.root.querySelector("#gl-arch").value;
    const count = Number(this.root.querySelector("#gl-count").value) || 10;
    try {
      const angle = Math.random() * Math.PI * 2;
      const res = await this.client.post("/api/vcell/release", {
        edits: this.edits, archetype: arch, count, control: true,
        x: Math.cos(angle) * 40, y: Math.sin(angle) * 40,
      });
      this.lastRelease = res;
      toast(`${count} × [${res.name}] and ${count} unmodified controls are now competing in the dish.`, {
        kind: "success", title: "Strain released",
        action: { label: "Watch", run: () => this.root.querySelector("#gl-watch")?.click() },
      });
      await this.refreshStrains();
      this.drawCompetition();
    } catch (err) {
      this.app.toast(err.message);
    }
  }

  async refreshStrains() {
    try {
      this.strains = await this.client.get("/api/strains");
      this.app.setStrains?.(this.strains);
    } catch {
      /* ignore */
    }
  }

  drawCompetition() {
    const canvas = this.root.querySelector("#gl-comp");
    if (!canvas) return;
    const strains = this.strains || [];
    const eng = this.lastRelease ? strains.find((s) => s.id === this.lastRelease.strain) : [...strains].reverse().find((s) => s.kind === "engineered");
    if (!eng) {
      drawChart(canvas, [], []);
      return;
    }
    const ctrl = strains.find((s) => s.id === eng.partner);
    const rows = this.app.history.filter((h) => h.strains && h.tick >= eng.born);
    const xs = rows.map((h) => h.tick);
    const series = [{ name: eng.name, color: "#ff6fa3", values: rows.map((h) => h.strains[eng.id] ?? 0) }];
    if (ctrl) series.push({ name: "unmodified control", color: "#4fd1c5", values: rows.map((h) => h.strains[ctrl.id] ?? 0) });
    drawChart(canvas, xs, series, { xLabel: (t) => `day ${(t / this.app.dayLength).toFixed(1)}` });
    const note = this.root.querySelector("#gl-comp-note");
    if (ctrl && rows.length > 1) {
      const a = rows[rows.length - 1].strains[eng.id] ?? 0;
      const b = rows[rows.length - 1].strains[ctrl.id] ?? 0;
      const a0 = rows[0].strains[eng.id] || 1;
      const b0 = rows[0].strains[ctrl.id] || 1;
      const days = (rows[rows.length - 1].tick - rows[0].tick) / this.app.dayLength;
      const w = days > 0 ? (Math.log((a + 0.5) / a0) - Math.log((b + 0.5) / b0)) / days : 0;
      note.textContent = `Now ${a} edited vs ${b} controls. Selection coefficient ≈ ${w >= 0 ? "+" : ""}${w.toFixed(2)} per day (${w > 0.05 ? "the edit is favoured" : w < -0.05 ? "the edit is selected against" : "about neutral so far"}).`;
    }
  }

  onHistory() {
    if (this.view === "eco" && this.root.offsetParent !== null) this.drawCompetition();
  }

  // ------------------------------------------------------------------ DNA editor
  openDna(key) {
    this.dnaGene = key;
    this.select(key, false);
    this.root.querySelector("#gl-dna").classList.remove("hidden");
    this.renderDna();
  }

  currentSeq(key) {
    return this.edits.genes[key]?.sequence || this.gene(key).sequence;
  }

  translate(seq) {
    const code = this.info.genetic_code;
    let out = "";
    for (let i = 0; i + 2 < seq.length; i += 3) {
      const aa = code[seq.slice(i, i + 3)] || "X";
      out += aa;
      if (aa === "*") break;
    }
    return out;
  }

  renderDna() {
    const key = this.dnaGene;
    const g = this.gene(key);
    const seq = this.currentSeq(key);
    const wt = g.sequence;
    const protein = this.translate(seq);
    const wtProtein = this.translate(wt);
    const active = new Set(g.active_sites);
    const core = new Set(g.core_sites);
    let html = "";
    for (let c = 0; c * 3 < seq.length; c++) {
      const codon = seq.slice(3 * c, 3 * c + 3);
      const aa = codon.length === 3 ? (this.info.genetic_code[codon] || "X") : "";
      const changed = codon !== wt.slice(3 * c, 3 * c + 3);
      const afterStop = protein.indexOf("*") >= 0 && c > protein.indexOf("*");
      html += `<span class="codon ${active.has(c) ? "active" : ""} ${core.has(c) ? "core" : ""} ${changed ? "changed" : ""} ${afterStop ? "dead" : ""}" title="codon ${c + 1}${active.has(c) ? " · active site" : core.has(c) ? " · buried core" : ""}">
        <span class="bases">${[...codon].map((b, k) => `<i data-i="${3 * c + k}" class="${b !== wt[3 * c + k] ? "mut" : ""}">${b}</i>`).join("")}</span>
        <em class="${aa === "*" ? "stop" : ""} ${aa && aa !== wtProtein[c] && c < wtProtein.length + 1 ? "aachg" : ""}">${aa === "*" ? "■" : aa}</em></span>`;
    }
    const muts = (this.result?.mutations || []).filter((m) => m.gene === key && m.dna);
    this.root.querySelector("#gl-dna").innerHTML = `
      <div class="dna-card">
        <div class="dna-head"><h3>${key} <small>${esc(g.product)} — ${esc(g.analog)}</small></h3><button class="close" id="dna-close" aria-label="Close">${icon("close")}</button></div>
        <p class="muted small">Click a base to mutate it (A→C→G→T). <b>Shift-click</b> deletes a base (frameshift), <b>Alt-click</b> inserts a copy.
          Outlined codons are the <b>active site</b>; shaded ones are the buried <b>core</b>. ■ = stop codon.
          This is an abridged coding sequence of ${wt.length / 3 - 1} codons, read with the standard genetic code.</p>
        <div class="dna-grid">${html}</div>
        <div class="dna-protein"><b>Protein</b> <code>${[...protein].map((a, i) => `<span class="${a !== wtProtein[i] ? "aachg" : ""}">${a}</span>`).join("")}</code></div>
        <div class="dna-report">${muts.length ? `<ul>${muts.map((m) => `<li><span class="tag">${esc(m.type)}</span> <code>${esc(m.dna)}</code> <code>${esc(m.protein)}</code> — ${esc(m.effect)}</li>`).join("")}</ul>` : '<p class="muted">Wild-type sequence.</p>'}</div>
        <div class="dna-foot"><button id="dna-reset">↺ wild-type sequence</button><button id="dna-done" class="active">done</button></div>
      </div>`;
    const q = (s) => this.root.querySelector(s);
    q("#dna-close").onclick = q("#dna-done").onclick = () => q("#gl-dna").classList.add("hidden");
    q("#dna-reset").onclick = () => {
      delete this.geneEdit(key, true).sequence;
      this.renderDna();
      this.renderGenes();
      this.schedule(0);
    };
    this.root.querySelectorAll(".dna-grid i[data-i]").forEach((el) => {
      el.onclick = (ev) => {
        const i = Number(el.dataset.i);
        let s = this.currentSeq(key);
        if (ev.shiftKey) s = s.slice(0, i) + s.slice(i + 1);
        else if (ev.altKey) s = s.slice(0, i) + s[i] + s.slice(i);
        else s = s.slice(0, i) + BASES[(BASES.indexOf(s[i]) + 1) % 4] + s.slice(i + 1);
        this.geneEdit(key, true).sequence = s;
        this.renderDna();
        this.renderGenes();
        this.schedule(500);
      };
    });
  }

  // ------------------------------------------------------------------ export
  exportCsv() {
    const r = this.result;
    if (!r) return;
    const lines = ["layer,feature,wild_type,edited,log2_fold_change"];
    for (const layer of ["transcriptome", "proteome", "metabolome", "fluxes"]) {
      for (const [k, fc] of Object.entries(r.log2fc[layer])) {
        lines.push([layer, k, r.wild_type.before[layer][k], r.mutant.before[layer][k], fc].join(","));
      }
    }
    for (const [k, v] of Object.entries(r.mutant.before.phenome)) {
      lines.push(["phenome", k, r.wild_type.before.phenome[k], v, ""].join(","));
    }
    lines.push("", `# time course: ${r.perturbation.label} at t=${r.perturbation.at} min`);
    const keys = Object.keys(r.wild_type.series);
    lines.push(["t_min", ...keys.map((k) => `WT:${k}`), ...keys.map((k) => `edited:${k}`)].join(","));
    r.t.forEach((t, i) => {
      lines.push([t, ...keys.map((k) => r.wild_type.series[k][i]), ...keys.map((k) => r.mutant.series[k][i])].join(","));
    });
    lines.push("", `# genotype: ${r.mutations.map((m) => `${m.gene} ${m.type} ${m.dna || ""} ${m.protein || ""}`).join("; ") || "wild type"}`);
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `genelab-${this.root.querySelector("#gl-preset").value}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
}
