// Tiny dependency-free canvas charts (line and stacked area).

function setup(canvas) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

const DIVISIONS = 4;

// An axis from 0 in DIVISIONS round steps (1, 2, 2.5 or 5 × 10^k) that covers v.
function niceAxis(v) {
  const raw = v > 1e-6 ? v / DIVISIONS : 0.25;
  const p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * p >= raw * (1 - 1e-9)) * p;
  return { max: step * DIVISIONS, step };
}

function fmt(v, step = 1) {
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (v >= 1e4) return `${(v / 1e3).toFixed(0)}k`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}k`;
  const decimals = (String(step).split(".")[1] || "").length; // enough for every multiple of step
  return v.toFixed(Math.min(decimals, 3));
}

export function ensureLegend(canvas, series) {
  let el = canvas.nextElementSibling;
  if (!el || !el.classList.contains("legend")) {
    el = document.createElement("div");
    el.className = "legend";
    canvas.after(el);
  }
  const html = series.map((s) => `<span><i style="background:${s.color}"></i>${s.name}</span>`).join("");
  if (el.innerHTML !== html) el.innerHTML = html;
}

/**
 * Draw a chart.
 * @param {HTMLCanvasElement} canvas
 * @param {number[]} xs  x values (ticks)
 * @param {{name:string,color:string,values:number[],axis?:"right"}[]} series
 * @param {{stacked?:boolean, xLabel?:(x:number)=>string, normalise?:boolean}} opts
 */
export function drawChart(canvas, xs, series, opts = {}) {
  const { ctx, w, h } = setup(canvas);
  ensureLegend(canvas, series);
  const pad = { l: 34, r: series.some((s) => s.axis === "right") ? 30 : 8, t: 6, b: 16 };
  const iw = w - pad.l - pad.r;
  const ih = h - pad.t - pad.b;
  const n = xs.length;
  ctx.font = "10px 'JetBrains Mono', Consolas, monospace";
  ctx.fillStyle = "rgba(160,200,205,0.6)";
  if (n < 2) {
    ctx.fillText("collecting data…", pad.l + 8, pad.t + ih / 2);
    return;
  }
  const x0 = xs[0];
  const x1 = xs[n - 1];
  const X = (x) => pad.l + ((x - x0) / Math.max(1, x1 - x0)) * iw;

  let stacks = null;
  let yAxis;
  const left = series.filter((s) => s.axis !== "right");
  const right = series.filter((s) => s.axis === "right");
  if (opts.stacked) {
    stacks = [];
    const total = new Float64Array(n);
    for (const s of left) {
      const lower = Float64Array.from(total);
      for (let i = 0; i < n; i++) total[i] += s.values[i] || 0;
      stacks.push({ s, lower, upper: Float64Array.from(total) });
    }
    if (opts.normalise) {
      for (const st of stacks) {
        for (let i = 0; i < n; i++) {
          const t = total[i] || 1;
          st.lower[i] /= t;
          st.upper[i] /= t;
        }
      }
      yAxis = { max: 1, step: 1 / DIVISIONS };
    } else {
      yAxis = niceAxis(Math.max(...total));
    }
  } else {
    yAxis = niceAxis(Math.max(1e-9, ...left.flatMap((s) => s.values)));
  }
  const rAxis = right.length ? niceAxis(Math.max(1e-9, ...right.flatMap((s) => s.values))) : null;
  const yMax = yAxis.max;
  const rMax = rAxis?.max ?? 1;
  const Y = (v) => pad.t + ih - (v / yMax) * ih;
  const YR = (v) => pad.t + ih - (v / rMax) * ih;

  // grid
  ctx.strokeStyle = "rgba(120,220,220,0.08)";
  ctx.lineWidth = 1;
  for (let k = 0; k <= DIVISIONS; k++) {
    const y = pad.t + (ih * k) / DIVISIONS;
    ctx.beginPath();
    ctx.moveTo(pad.l, y);
    ctx.lineTo(pad.l + iw, y);
    ctx.stroke();
    const v = yAxis.step * (DIVISIONS - k);
    ctx.fillText(opts.normalise ? `${Math.round(v * 100)}%` : fmt(v, yAxis.step), 2, y + 3);
    if (rAxis) ctx.fillText(fmt(rAxis.step * (DIVISIONS - k), rAxis.step), pad.l + iw + 3, y + 3);
  }
  const label = opts.xLabel || ((x) => `${fmt(x)}`);
  ctx.fillText(label(x0), pad.l, h - 3);
  const lastLabel = label(x1);
  ctx.fillText(lastLabel, pad.l + iw - ctx.measureText(lastLabel).width, h - 3);

  if (stacks) {
    for (const { s, lower, upper } of stacks) {
      ctx.beginPath();
      for (let i = 0; i < n; i++) ctx.lineTo(X(xs[i]), Y(upper[i]));
      for (let i = n - 1; i >= 0; i--) ctx.lineTo(X(xs[i]), Y(lower[i]));
      ctx.closePath();
      ctx.fillStyle = s.color;
      ctx.globalAlpha = 0.75;
      ctx.fill();
      ctx.globalAlpha = 1;
    }
  }
  const lines = stacks ? right : series;
  for (const s of lines) {
    const Yf = s.axis === "right" ? YR : Y;
    ctx.beginPath();
    for (let i = 0; i < n; i++) {
      const px = X(xs[i]);
      const py = Yf(s.values[i] || 0);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 1.6;
    ctx.setLineDash(s.dash ? [4, 3] : []);
    ctx.stroke();
  }
  ctx.setLineDash([]);
}
