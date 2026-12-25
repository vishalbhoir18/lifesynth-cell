// Plain-language explanations of what the simulation is doing right now.
const pct = (a, b) => (b > 0 ? Math.round((100 * a) / b) : 0);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function timeOfDay(phase) {
  if (phase < 0.2 || phase > 0.8) return ["night", "it is dark, so producers cannot photosynthesise and everyone lives on stored energy"];
  if (phase < 0.3) return ["dawn", "light is returning and photosynthesis is restarting"];
  if (phase > 0.7) return ["dusk", "the light is fading"];
  return ["daytime", "sunlight powers the producers"];
}

/** A 2–4 sentence story of the ecosystem, from the latest statistics. Returns HTML. */
export function ecosystemStory(history, header) {
  if (!header) return "The dish is waking up…";
  const s = history[history.length - 1];
  if (!s) return "Collecting the first measurements…";
  const old = history[Math.max(0, history.length - 12)];
  const day = Math.floor(header.day) + 1;
  const [tod, todText] = timeOfDay(header.day_phase);
  const N = header.population;
  const out = [];
  out.push(`<b>Day ${day}, ${tod}</b>: ${todText}.`);

  let trend = "steady";
  if (old && old.population > 0) {
    const ch = (N - old.population) / old.population;
    if (ch > 0.25) trend = "booming";
    else if (ch > 0.08) trend = "growing";
    else if (ch < -0.25) trend = "crashing";
    else if (ch < -0.08) trend = "shrinking";
  }
  out.push(`<b>${N}</b> organisms from <b>${header.species_alive}</b> species; the population is <b>${trend}</b>.`);

  const roles = [
    ["producers that make food from light", s.autotrophs],
    ["plant-eaters (herbivores)", s.herbivores],
    ["omnivores", s.omnivores],
    ["predators", s.carnivores],
  ];
  const top = [...roles].sort((a, b) => b[1] - a[1])[0];
  let web = `Most (${pct(top[1], N)}%) are ${top[0]}`;
  if (top[0] !== "predators") web += s.carnivores > 0 ? `, and ${s.carnivores} predators hunt them.` : ", and no predators survive.";
  else web += ".";
  out.push(web);

  if (old) {
    const a0 = old.algae_biomass;
    const a1 = s.algae_biomass;
    if (a0 > 0 && a1 < 0.7 * a0 && s.herbivores > 0.3 * N) {
      out.push("Grazers are eating algae faster than it regrows, so a population crash may follow (a predator–prey cycle).");
    } else if (a0 > 0 && a1 > 1.4 * a0) {
      out.push("Algae are blooming, so expect the plant-eaters to boom next.");
    }
    if (s.max_cells > old.max_cells) out.push(`New record: an organism with <b>${s.max_cells} cells</b> has developed.`);
    else if (s.species > old.species + 1) out.push("New species are branching off. See the Phylogeny tab.");
  }
  if (s.max_generation >= 3 && out.length < 5) {
    out.push(`Generation <b>${s.max_generation}</b>; bodies average ${Number(s.mean_cells).toFixed(1)} cells, and the largest has ${s.max_cells}.`);
  }
  return out.slice(0, 5).join(" ");
}

const LAYER_WORDS = {
  N: "internal nutrients", C: "sugar", ATP: "ATP (energy)", AA: "amino acids", LIP: "lipid stores", ROS: "toxic reactive oxygen (ROS)",
};

function foldText(fc) {
  const f = 2 ** fc;
  if (f >= 100) return "over 100×";
  if (f >= 1.5) return `${f.toFixed(f >= 10 ? 0 : 1)}×`;
  if (f <= 0.01) return "almost 0";
  return `${(f * 100).toFixed(0)}%`;
}

function topChanges(obj, n = 3, min = 0.58) {
  return Object.entries(obj)
    .filter(([, v]) => Math.abs(v) >= min)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
    .slice(0, n);
}

function describeMutation(m, genes) {
  const g = genes[m.gene];
  const name = `<i>${m.gene}</i> (${g ? esc(g.product.toLowerCase()) : ""})`;
  switch (m.type) {
    case "knockout": return `deleted ${name}`;
    case "promoter": return `changed the promoter of ${name}: ${esc(m.effect)}`;
    case "RNAi": return `knocked down ${name} with RNA interference`;
    case "cis-regulatory": return `edited the switch of ${name}: ${esc(m.effect)}`;
    default: return `introduced a <b>${esc(m.type)}</b> mutation in ${name} (${esc(m.protein || m.dna || "")}): ${esc(m.effect)}`;
  }
}

/** Layer-by-layer story of a Gene Lab result. Returns an array of [layer, html] rows. */
export function geneLabStory(r, info) {
  const genes = Object.fromEntries(info.genes.map((g) => [g.key, g]));
  if (!r.mutations.length) {
    return [["Start", "This is the <b>wild type</b>, the unmodified reference cell. Choose an experiment above, or change a gene on the left, and this panel will explain the effect layer by layer."]];
  }
  const rows = [];
  rows.push(["Genome", `You ${r.mutations.map((m) => describeMutation(m, genes)).join("; ")}.`]);
  const fmtList = (list) => list.map(([k, v]) => `<i>${k}</i> ${v > 0 ? "↑" : "↓"} ${foldText(v)}`).join(", ");
  const tx = topChanges(r.log2fc.transcriptome);
  rows.push(["Transcriptome", tx.length ? `mRNA levels changed: ${fmtList(tx)}.` : "mRNA levels barely changed."]);
  const pr = topChanges(r.log2fc.proteome);
  let ptxt = pr.length ? `Protein levels changed: ${fmtList(pr)}.` : "Protein levels barely changed.";
  const dead = r.mutations.filter((m) => /nonsense|frameshift|start-loss/.test(m.type) || (m.type === "missense" && /×0\.0/.test(m.effect)));
  for (const m of dead) {
    if ((r.log2fc.transcriptome[m.gene] ?? 0) > 0.3) {
      ptxt += ` <b>Note:</b> <i>${m.gene}</i> mRNA went <b>up</b>, but its protein no longer works. Measuring the transcriptome alone would mislead you.`;
    }
  }
  rows.push(["Proteome", ptxt]);
  const met = topChanges(r.log2fc.metabolome, 2, 0.4);
  rows.push(["Metabolome", met.length ? `${met.map(([k, v]) => `${LAYER_WORDS[k] || k} ${v > 0 ? "rose" : "fell"} to ${foldText(v)}`).join("; ")}.` : "Metabolite pools stayed close to normal."]);
  const gW = r.wild_type.before.phenome.growth_rate;
  const gM = r.mutant.before.phenome.growth_rate;
  const ratio = gW > 0 ? gM / gW : 0;
  let phen;
  if (!r.mutant.before.phenome.viable) phen = "The cell <b>cannot survive</b>: growth has stopped.";
  else if (ratio < 0.9) phen = `The cell grows at <b>${Math.round(ratio * 100)}%</b> of the normal rate (doubling every ${Math.round(r.mutant.before.phenome.doubling_time)} min instead of ${Math.round(r.wild_type.before.phenome.doubling_time)}).`;
  else if (ratio > 1.05) phen = `The cell grows <b>faster</b> than the wild type (${Math.round(ratio * 100)}%).`;
  else phen = "Growth is essentially normal.";
  if (r.perturbation.type !== "none") {
    const aW = r.wild_type.after.phenome.growth_rate;
    const aM = r.mutant.after.phenome.growth_rate;
    phen += ` After "${esc(r.perturbation.label.split(":")[0].toLowerCase())}" it grows at ${aW > 1e-6 ? Math.round((100 * aM) / aW) : 0}% of the wild type.`;
  }
  rows.push(["Phenome", phen]);
  const m = r.ecology.multipliers;
  const eco = [];
  const pctTxt = (v) => `${Math.round(v * 100)}%`;
  if (m.photosynthesis < 0.9 || m.photosynthesis > 1.1) eco.push(`photosynthesise at ${pctTxt(m.photosynthesis)}`);
  if (m.digestion < 0.9 || m.digestion > 1.1) eco.push(`digest food at ${pctTxt(m.digestion)}`);
  if (m.motility < 0.9 || m.motility > 1.1) eco.push(`swim at ${pctTxt(m.motility)} power`);
  if (m.storage < 0.9 || m.storage > 1.1) eco.push(`store ${pctTxt(m.storage)} of the usual energy`);
  if (m.growth < 0.9 || m.growth > 1.1) eco.push(`develop and reproduce at ${pctTxt(m.growth)} speed`);
  if (m.stress > 1.5) eco.push(`be <b>damaged by bright light</b> (ROS ×${m.stress.toFixed(0)})`);
  rows.push(["Ecology", eco.length ? `In the dish this organism would ${eco.join(", ")}. Release it to see if natural selection agrees.` : "In the dish it should behave like its unmodified relatives, so this is a neutral change."]);
  return rows;
}
