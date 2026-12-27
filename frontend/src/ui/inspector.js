// Organism inspector: physiology, genome, developmental body plan and a live brain diagram.
import { icon } from "./icons.js";

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// Same Okabe-Ito role palette as the charts in app.js.
const ROLE_COLORS = { autotroph: "#009E73", herbivore: "#56B4E9", omnivore: "#F0E442", carnivore: "#D55E00" };
const ROLE_LABEL = { autotroph: "producer", herbivore: "herbivore", omnivore: "omnivore", carnivore: "carnivore" };
const ROLE_SENTENCE = {
  autotroph: "makes its own food from light (photosynthesis)",
  herbivore: "grazes on algae",
  omnivore: "eats both algae and meat",
  carnivore: "hunts and eats other organisms",
};
const SECTION_TIPS = {
  body: "How this organism develops. Cell 0 is the fertilised egg; each body-plan gene adds one cell in a direction, and that cell specialises. Colours show cell types.",
  brain: "A tiny recurrent neural network. Left: 27 senses. Middle: 12 hidden neurons with memory. Right: 5 actions. Teal = positive, red = negative; brightness = activity right now. Lines are the strongest synapses.",
  genome: "Heritable traits. Each has a value within biological limits, and mutations nudge them every generation. Hover a trait for its meaning.",
  lineage: "This organism's species, and the chain of ancestral species it evolved from.",
};

function summary(d) {
  const n = d.cells.length;
  const plan = d.body_plan.length;
  const e = d.energy / Math.max(d.storage, 1e-9);
  const parts = [`A <b>${ROLE_LABEL[d.role]}</b> that ${ROLE_SENTENCE[d.role]}, with <b>${n} cell${n > 1 ? "s" : ""}</b>`];
  if (plan > n) parts[0] += ` (still developing, ${plan - n} to go)`;
  parts[0] += ` in generation ${d.generation}.`;
  if (d.health < 0.5) parts.push("It is <b>injured</b>.");
  if (e < 0.2) parts.push("It is <b>starving</b>.");
  else if (e > 0.7) parts.push("It is well fed and close to reproducing.");
  if (d.gut > 0.05) parts.push(`It is digesting ${d.gut.toFixed(1)} units of food in its vacuoles.`);
  if (d.children) parts.push(`It has had ${d.children} offspring${d.kills ? ` and caught ${d.kills} prey` : ""}.`);
  return parts.join(" ");
}

export class Inspector {
  constructor(root, info) {
    this.root = root;
    this.info = info;
    this.follow = false;
    this.onClose = () => {};
    this.onFollow = () => {};
  }

  clear() {
    this.root.innerHTML = "";
  }

  render(d) {
    const types = this.info.cell_types;
    const t = d.traits;
    const bar = (label, frac, value, tip) =>
      `<span data-tip="${esc(tip)}">${label}</span><div class="bar"><i style="width:${Math.max(0, Math.min(1, frac)) * 100}%"></i></div><span class="v">${value}</span>`;
    const traitsHtml = this.info.genome.traits
      .map((tr, i) => {
        const v = t[tr.name];
        const shown = tr.scale === "log" || v > 100 ? Math.round(v).toLocaleString() : v.toFixed(2);
        return `<span data-tip="${esc(tr.desc)}">${esc(tr.name.replace(/_/g, " "))}</span><div class="bar"><i style="width:${d.traits_normalised[i] * 100}%;background:hsl(${190 - i * 14},70%,55%)"></i></div><span class="v">${shown}</span>`;
      })
      .join("");
    const species = d.lineage.map((s) => `<b>${esc(s.name)}</b>`).join(" ← ");
    const parents = d.parent < 0 ? "a founder (no parent in the dish)"
      : d.parent2 >= 0 ? `organisms #${d.parent} × #${d.parent2} (sexual)` : `organism #${d.parent} (budding)`;
    const barcode = d.barcode ? `<div class="barcode" data-tip="A neutral 64-letter DNA marker inherited from one parent. It mutates at a steady rate and has no effect on the organism, so the number of differences between two barcodes shows how long ago their lineages split (a molecular clock).">barcode <code>${d.barcode.match(/.{1,16}/g).join(" ")}</code></div>` : "";
    const lineage = `${species || "–"}<div>Offspring of ${parents}.</div>${barcode}`;
    const sec = (key, title, sub) => `<h3>${title} <small>${sub}</small><button class="info" data-tip="${esc(SECTION_TIPS[key])}">${icon("info")}</button></h3>`;
    this.root.innerHTML = `
      <div class="insp-head">
        <div>
          <h2>${esc(d.species?.name ?? "unknown species")}</h2>
          <span class="role" style="border-color:${ROLE_COLORS[d.role]};color:${ROLE_COLORS[d.role]}">${ROLE_LABEL[d.role]}</span>
          <span class="muted" style="margin-left:6px">organism #${d.id}</span>
        </div>
        <div class="insp-actions">
          <button id="insp-follow" class="icon-btn ${this.follow ? "active" : ""}" aria-label="Follow" data-tip="Camera follows this organism (F)">${icon("target")}</button>
          <button class="close icon-btn" id="insp-close" aria-label="Close" data-tip="Close (Esc)">${icon("close")}</button>
        </div>
      </div>
      <p class="insp-summary">${summary(d)}</p>
      ${d.strain ? `<div class="strain-chip ${d.strain.kind}">${icon("dna")} ${d.strain.kind === "engineered" ? "Engineered in the Gene Lab" : "Unmodified control"}: <b>${esc(d.strain.name)}</b>
        ${d.strain.kind === "engineered" ? `<br><small>${Object.entries(d.strain.multipliers).map(([k, v]) => `${k} ×${v.toFixed(2)}`).join(" · ")}</small>` : ""}</div>` : ""}
      <div class="bars">
        ${bar("energy", d.energy / Math.max(d.storage, 1e-9), `${d.energy.toFixed(1)}/${d.storage.toFixed(0)}`, "Stored energy (biomass) out of its capacity. It reproduces when this is high and starves at zero.")}
        ${bar("health", d.health, d.health.toFixed(2), "Tissue integrity: lowered by bites, starvation and bright-light damage; slowly repaired")}
        ${bar("age", d.age / t.lifespan, d.age.toLocaleString(), "Age in steps, compared with its genetic lifespan. The risk of death rises steeply with age (Gompertz law).")}
      </div>
      <div class="kv">
        <div data-tip="How many generations of ancestors this organism has"><b>${d.generation}</b><span>generation</span></div>
        <div data-tip="Cells built so far / cells in its body plan"><b>${d.cells.length}/${d.body_plan.length}</b><span>cells / plan</span></div>
        <div data-tip="Offspring it has produced"><b>${d.children}</b><span>offspring</span></div>
        <div data-tip="Energy gained from eating algae"><b>${d.eaten_plant.toFixed(0)}</b><span>algae eaten</span></div>
        <div data-tip="Energy gained from meat and prey"><b>${d.eaten_meat.toFixed(0)}</b><span>meat eaten</span></div>
        <div data-tip="Energy made by its own photosynthesis"><b>${d.photosynthesised.toFixed(0)}</b><span>photosynth.</span></div>
      </div>
      <div class="insp-section">${sec("body", "Body plan", "how it develops from one cell")}${this.bodySvg(d, types)}</div>
      <div class="insp-section">${sec("brain", "Brain", `working live · ${this.info.brain.weights} synapses`)}${this.brainSvg(d.brain)}</div>
      <div class="insp-section">${sec("genome", "Genome", "inherited traits")}<div class="bars">${traitsHtml}</div></div>
      <div class="insp-section">${sec("lineage", "Lineage", "where it came from")}<div class="lineage">${lineage}</div></div>`;
    this.root.querySelector("#insp-close").onclick = () => this.onClose();
    this.root.querySelector("#insp-follow").onclick = () => {
      this.follow = !this.follow;
      this.onFollow(this.follow);
      this.root.querySelector("#insp-follow").classList.toggle("active", this.follow);
    };
  }

  bodySvg(d, types) {
    const W = 330, H = 150, r = 15;
    const pts = d.body_plan.map((g, k) => {
      const developed = k < d.cells.length;
      const hex = developed ? d.cells[k].hex : null;
      return { g, k, developed, hex };
    });
    const dev = pts.filter((p) => p.developed);
    const xy = dev.map((p) => [(p.hex[0] + p.hex[1] / 2) * 2 * r * 0.92, -(p.hex[1] * Math.sqrt(3) / 2) * 2 * r * 0.92]);
    const mx = xy.reduce((a, p) => a + p[0], 0) / Math.max(1, xy.length);
    const my = xy.reduce((a, p) => a + p[1], 0) / Math.max(1, xy.length);
    const circles = dev
      .map((p, i) => {
        const [x, y] = xy[i];
        const ct = types[p.g.type];
        return `<circle cx="${x - mx + 110}" cy="${y - my + H / 2}" r="${r}" fill="${ct.color}" fill-opacity="0.35" stroke="${ct.color}" stroke-width="2"><title>${esc(ct.name)}: ${esc(ct.role)}</title></circle>
                <text x="${x - mx + 110}" y="${y - my + H / 2 + 3}" text-anchor="middle">${p.k}</text>`;
      })
      .join("");
    const arrow = `<path d="M 200 ${H / 2} l 26 0 m -7 -5 l 7 5 l -7 5" stroke="#7f9ba3" fill="none"/><text x="230" y="${H / 2 + 3}">heading</text>`;
    const pending = pts.filter((p) => !p.developed).length;
    const legend = [...new Set(d.body_plan.map((g) => g.type))]
      .map((ty, i) => `<circle cx="${8}" cy="${12 + i * 14}" r="4" fill="${types[ty].color}"/><text x="16" y="${15 + i * 14}">${types[ty].name.toLowerCase()}</text>`)
      .join("");
    return `<svg class="body" viewBox="0 0 ${W} ${H}" width="100%">${legend}${circles}${arrow}
      ${pending ? `<text x="${W - 4}" y="${H - 6}" text-anchor="end">${pending} cell(s) still to develop</text>` : ""}</svg>`;
  }

  brainSvg(b) {
    const ins = this.info.brain.inputs.map((x) => x.name);
    const outs = this.info.brain.outputs.map((x) => x.name);
    const H = this.info.brain.hidden;
    const W = 330, rowH = 11.5, top = 8;
    const height = top * 2 + ins.length * rowH;
    const xi = 92, xh = 190, xo = 262;
    const yi = (i) => top + i * rowH + 4;
    const yh = (i) => top + (i + 0.5) * ((ins.length * rowH) / H);
    const yo = (i) => top + (i + 0.5) * ((ins.length * rowH) / outs.length);
    const col = (v) => (v >= 0 ? `rgba(79,209,197,${Math.min(1, Math.abs(v))})` : `rgba(255,111,111,${Math.min(1, Math.abs(v))})`);
    let edges = "";
    for (let h = 0; h < H; h++) {
      for (let i = 0; i < ins.length; i++) {
        const w = b.w_ih[h][i];
        if (Math.abs(w) < 0.35) continue;
        edges += `<line x1="${xi}" y1="${yi(i)}" x2="${xh}" y2="${yh(h)}" stroke="${col(w / 3)}" stroke-width="${Math.min(2.2, Math.abs(w))}"/>`;
      }
    }
    for (let o = 0; o < outs.length; o++) {
      for (let h = 0; h < H; h++) {
        const w = b.w_ho[o][h];
        if (Math.abs(w) < 0.35) continue;
        edges += `<line x1="${xh}" y1="${yh(h)}" x2="${xo}" y2="${yo(o)}" stroke="${col(w / 3)}" stroke-width="${Math.min(2.2, Math.abs(w))}"/>`;
      }
    }
    const node = (x, y, v, title) =>
      `<circle cx="${x}" cy="${y}" r="4.2" fill="${col(v)}" stroke="rgba(200,240,240,.35)"><title>${esc(title)}: ${v.toFixed(2)}</title></circle>`;
    let nodes = "";
    ins.forEach((name, i) => {
      nodes += node(xi, yi(i), b.inputs[i], name);
      nodes += `<text x="${xi - 8}" y="${yi(i) + 3}" text-anchor="end">${name}</text>`;
    });
    for (let h = 0; h < H; h++) nodes += node(xh, yh(h), b.hidden[h], `hidden ${h}`);
    outs.forEach((name, o) => {
      nodes += node(xo, yo(o), b.outputs[o], name);
      nodes += `<text x="${xo + 8}" y="${yo(o) + 3}">${name}</text>`;
    });
    return `<svg class="brain" viewBox="0 0 ${W} ${height}" width="100%">${edges}${nodes}</svg>`;
  }
}
