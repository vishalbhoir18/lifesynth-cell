// Time-scaled phylogenetic tree of species (canvas).
// x = time, one row per species, a vertical connector at each speciation event,
// line width ~ log(peak population), colour = the lineage's heritable hue.

export function drawPhylogeny(canvas, data, onHover) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const nodes = data.nodes;
  if (!nodes.length) return;
  const now = data.tick;
  const byId = new Map(nodes.map((n) => [n.id, { ...n, children: [] }]));
  const roots = [];
  for (const n of byId.values()) {
    const p = byId.get(n.parent);
    if (p) p.children.push(n);
    else roots.push(n);
  }
  // Depth-first leaf ordering keeps sister species next to each other.
  const order = [];
  const visit = (n) => {
    n.children.sort((a, b) => a.born - b.born);
    order.push(n);
    n.children.forEach(visit);
  };
  roots.sort((a, b) => a.born - b.born).forEach(visit);
  const pad = { l: 16, r: 260, t: 20, b: 26 };
  const rowH = Math.max(3, Math.min(18, (h - pad.t - pad.b) / order.length));
  const X = (t) => pad.l + (t / Math.max(1, now)) * (w - pad.l - pad.r);
  order.forEach((n, i) => (n.y = pad.t + i * rowH + rowH / 2));
  ctx.font = "11px 'JetBrains Mono', Consolas, monospace";
  // time axis
  ctx.fillStyle = "rgba(160,200,205,0.6)";
  ctx.strokeStyle = "rgba(120,220,220,0.08)";
  for (let k = 0; k <= 5; k++) {
    const t = (now * k) / 5;
    const x = X(t);
    ctx.beginPath();
    ctx.moveTo(x, pad.t - 6);
    ctx.lineTo(x, h - pad.b);
    ctx.stroke();
    ctx.fillText(`t=${Math.round(t).toLocaleString()}`, x + 2, h - 8);
  }
  const hits = [];
  for (const n of order) {
    const end = n.extinct ?? now;
    const color = `hsl(${Math.round(n.hue * 360)},70%,${n.count ? 60 : 38}%)`;
    const lw = Math.max(1, Math.min(rowH * 0.8, 1 + Math.log2(1 + n.peak)));
    const p = byId.get(n.parent);
    if (p) {
      ctx.strokeStyle = "rgba(160,200,205,0.35)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(X(n.born), p.y);
      ctx.lineTo(X(n.born), n.y);
      ctx.stroke();
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.beginPath();
    ctx.moveTo(X(n.born), n.y);
    ctx.lineTo(X(end), n.y);
    ctx.stroke();
    if (n.count > 0) {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(X(end), n.y, Math.min(6, 2 + Math.log2(1 + n.count)), 0, Math.PI * 2);
      ctx.fill();
      if (rowH >= 9 || n.count >= 10) {
        ctx.fillStyle = "rgba(216,236,240,0.9)";
        ctx.fillText(`${n.name}  (${n.count}, ${n.cells}c)`, X(end) + 10, n.y + 4);
      }
    }
    hits.push({ x0: X(n.born), x1: X(end), y: n.y, n });
  }
  canvas.onmousemove = (ev) => {
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    const hit = hits.find((s) => Math.abs(s.y - my) < Math.max(4, rowH / 2) && mx >= s.x0 - 4 && mx <= s.x1 + 8);
    onHover?.(hit?.n ?? null, ev);
  };
  canvas.onmouseleave = () => onHover?.(null);
}
