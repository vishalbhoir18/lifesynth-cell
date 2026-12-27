// The legend: what every colour and shape in the dish means.
const FUNCTION = {
  protocyte: "the ancestor: does a bit of everything",
  photocyte: "makes food from light",
  flagellocyte: "swims (beating flagellum)",
  phagocyte: "eats food and bites prey",
  oculocyte: "eyespot: sees further",
  spinocyte: "spines for defence",
  lipocyte: "stores energy as fat",
};

const MODE_NOTE = {
  type: "Glowing membranes show the <b>cell type</b>:",
  lineage: "Membranes now show <b>family</b>: relatives share a colour. Organelles still show cell type:",
  energy: "Membranes now show <b>energy</b> on a dark-to-bright scale: dark purple = starving, bright yellow = well fed. Organelles show cell type:",
  strain: "Membranes now show <b>Gene Lab strains</b>: <span style='color:#ff6fb0'>pink = engineered</span>, <span style='color:#5fe8dc'>cyan = unmodified control</span>. Cell types:",
};

const attr = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// One shape per cell type, matching the chart legend symbols in charts.js, so
// no entry is identified by colour alone. Each type also has its own 3D shape.
const SYMBOL = {
  protocyte: "\u25CF", photocyte: "\u25B2", flagellocyte: "\u25A0", phagocyte: "\u25C6",
  oculocyte: "\u2605", spinocyte: "\u271A", lipocyte: "\u25BC",
};

export function buildLegend(host, cellTypes, mode = "type") {
  const cells = cellTypes
    .map((c) => `<li data-tip="${attr(`${c.name}: ${c.role}. Real-world analogue: ${c.analogue}.`)}"><span class="sw" style="--c:${c.color}"></span><b><span aria-hidden="true" style="color:${c.color}">${SYMBOL[c.key] || ""}</span> ${attr(c.name)}</b><span>${FUNCTION[c.key] || ""}</span></li>`)
    .join("");
  host.innerHTML = `
    <p class="legend-note">${MODE_NOTE[mode] || MODE_NOTE.type}</p>
    <ul class="legend-cells">${cells}</ul>
    <p class="legend-note">Cells stuck together are <b>one multicellular organism</b>.</p>
    <ul class="legend-misc">
      <li data-tip="Small green clusters: algae, the base of the food web. They grow where light and nutrients are plentiful."><span class="sw dot" style="--c:#58c84a"></span><b>Algae</b><span>food for plant-eaters</span></li>
      <li data-tip="Brown chunks: the remains of dead organisms. Decomposers slowly return them to dissolved nutrients."><span class="sw dot" style="--c:#8a3b2a"></span><b>Detritus</b><span>dead organic matter</span></li>
      <li data-tip="Teal glow on the dish floor: dissolved nutrients (the 'soil' of the dish)."><span class="sw bar" style="--c:#1aa3a3"></span><b>Nutrients</b><span>teal glow</span></li>
      <li data-tip="Warm shimmering patches: sunlight. It follows a day–night cycle and the bright patches drift."><span class="sw bar" style="--c:#e0b04a"></span><b>Light</b><span>warm patches</span></li>
    </ul>`;
}
