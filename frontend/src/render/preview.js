// Replays a short recording of the real engine with the normal renderer, so the dish is alive while
// the in-browser engine downloads. The recording (public/preview/dish.bin, about 200 KB) is made by
// frontend/scripts/record_preview.py; its format is described there.
import { decodeFrame } from "../net/protocol.js";
import { OrganismRenderer } from "./organisms.js";

const ANGLE = Math.PI / 32767;

export async function loadPreview(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status} ${res.statusText}`);
  const rec = decodeFrame(await res.arrayBuffer());
  if (rec.header.type !== "preview" || rec.header.version !== 1) throw new Error(`${url}: not a version 1 preview`);
  return rec;
}

export class PreviewPlayer {
  constructor(stage, models, dish, rec) {
    this.stage = stage;
    this.dish = dish;
    this.rec = rec;
    this.k = -1;
    this.timer = 0;
    this.renderer = new OrganismRenderer(stage, models, rec.header.cell_types);
    // Where each track's poses start in track_pose.
    const span = rec.track_span;
    this.poseStart = new Uint32Array(rec.track_id.length);
    for (let t = 1; t < this.poseStart.length; t++) this.poseStart[t] = this.poseStart[t - 1] + span[(t - 1) * 4 + 1];
  }

  start() {
    const h = this.rec.header;
    if (this.dish.radius !== h.dish_radius) this.dish.setRadius(h.dish_radius);
    this.dish.setFields({ header: { grid: h.grid }, nutrients: this.rec.nutrients, light: this.rec.light, pheromone: this.rec.pheromone });
    this.next();
    this.timer = setInterval(() => this.next(), h.frame_ms);
  }

  next() {
    this.k = (this.k + 1) % this.rec.header.frames;
    this.renderer.ingest(this.frameAt(this.k));
    this.stage.setDaylight(this.rec.day[this.k] / 255);
  }

  update(now) {
    this.renderer.update(now);
  }

  stop() {
    clearInterval(this.timer);
    this.renderer.dispose();
  }

  // Rebuild frame k in the layout of a live frame (see protocol.py), for OrganismRenderer.ingest.
  frameAt(k) {
    const { header: h, track_id: ids, track_span: span, track_pose: pose, cell_local: local, cell_info: info } = this.rec;
    const ps = h.pos_scale;
    const ls = h.local_scale;
    const rs = h.radius_scale;
    const live = [];
    let cellCount = 0;
    for (let t = 0; t < ids.length; t++) {
      const first = span[t * 4];
      if (k >= first && k < first + span[t * 4 + 1]) {
        live.push(t);
        cellCount += span[t * 4 + 3];
      }
    }
    const N = live.length;
    const orgs = new Float32Array(N * 7);
    const orgId = new Uint32Array(N);
    const cells = new Float32Array(cellCount * 6);
    const cellOrg = new Uint32Array(cellCount);
    let m = 0;
    for (let j = 0; j < N; j++) {
      const t = live[j];
      const p = (this.poseStart[t] + k - span[t * 4]) * 3;
      const x = pose[p] / ps;
      const y = pose[p + 1] / ps;
      const a = pose[p + 2] * ANGLE;
      const n = span[t * 4 + 3];
      orgs.set([x, y, a, 1, 1, 0, n], j * 7);
      orgId[j] = ids[t];
      const c = Math.cos(a);
      const s = Math.sin(a);
      for (let r = span[t * 4 + 2], end = r + n; r < end; r++, m++) {
        const lx = local[r * 4] / ls;
        const ly = local[r * 4 + 1] / ls;
        cells[m * 6] = x + c * lx - s * ly;
        cells[m * 6 + 1] = y + s * lx + c * ly;
        cells[m * 6 + 2] = a + local[r * 4 + 2] * ANGLE;
        cells[m * 6 + 3] = local[r * 4 + 3] / rs;
        cells[m * 6 + 4] = info[r * 2];
        cells[m * 6 + 5] = info[r * 2 + 1] / 255;
        cellOrg[m] = j;
      }
    }
    return {
      header: { tick: h.tick0 + k * h.ticks_per_frame, day_factor: this.rec.day[k] / 255 },
      orgs, org_id: orgId, org_strain: new Uint16Array(N), org_role: new Uint8Array(N), cells, cell_org: cellOrg,
      food: this.foodAt(k),
    };
  }

  foodAt(k) {
    const { header: h, food_pos: pos, food_span: span, food_info: info } = this.rec;
    const out = [];
    for (let f = 0; f < span.length / 2; f++) {
      const first = span[f * 2];
      const len = span[f * 2 + 1];
      if (k < first || k >= first + len) continue;
      const w = len > 1 ? (k - first) / (len - 1) : 0;
      const biomass = (info[f * 3 + 1] * (1 - w) + info[f * 3 + 2] * w) / h.biomass_scale;
      out.push(pos[f * 2] / h.pos_scale, pos[f * 2 + 1] / h.pos_scale, biomass, info[f * 3]);
    }
    return Float32Array.from(out);
  }
}
