// Instanced rendering of every cell and food particle, with smooth interpolation between
// server frames (about 20 Hz) at display rate (60+ Hz).
import * as THREE from "three";
import { CELL_MODELS } from "./models.js";

const tmpColor = new THREE.Color();

// Viridis: a perceptually uniform sequential scale. Unlike the old red-to-green
// ramp it stays ordered under every colour-vision deficiency and in greyscale,
// because brightness rises monotonically with the value.
const VIRIDIS = ["#440154", "#482878", "#3F4788", "#31688E", "#26828E",
  "#1F9E89", "#35B779", "#6ECE58", "#B5DE2B", "#FDE725"].map((c) => new THREE.Color(c));

function viridis(t, out) {
  const x = Math.min(1, Math.max(0, t)) * (VIRIDIS.length - 1);
  const i = Math.min(VIRIDIS.length - 2, Math.floor(x));
  return out.copy(VIRIDIS[i]).lerp(VIRIDIS[i + 1], x - i);
}

function bodyMaterial(uniforms) {
  const mat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.45, metalness: 0.05 });
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uTime = uniforms.uTime;
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        attribute float aEmit; attribute float aFlag; varying float vEmit; uniform float uTime;`,
      )
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        vEmit = aEmit;
        float seed = 0.0;
        #ifdef USE_INSTANCING
          seed = instanceMatrix[3].x * 0.37 + instanceMatrix[3].z * 0.61;
        #endif
        // A beating flagellum: a travelling wave whose amplitude grows towards the tip.
        float fx = max(-position.x - 0.9, 0.0) * aFlag;
        transformed.z += sin(fx * 2.6 - uTime * 11.0 + seed) * 0.24 * fx;
        transformed.y += sin(fx * 2.1 - uTime * 7.0 + seed) * 0.05 * fx;`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\nvarying float vEmit;`)
      .replace(
        "#include <emissivemap_fragment>",
        `#include <emissivemap_fragment>
        totalEmissiveRadiance += diffuseColor.rgb * vEmit * 1.4;`,
      );
  };
  return mat;
}

function membraneMaterial() {
  return new THREE.ShaderMaterial({
    uniforms: { uOpacity: { value: 1.0 } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    vertexShader: /* glsl */ `
      varying vec3 vN; varying vec3 vV; varying vec3 vC;
      void main() {
        mat4 im = mat4(1.0);
        #ifdef USE_INSTANCING
          im = instanceMatrix;
        #endif
        vec4 world = modelMatrix * im * vec4(position, 1.0);
        vN = normalize(mat3(modelMatrix) * mat3(im) * normal);
        vV = normalize(cameraPosition - world.xyz);
        vC = vec3(1.0);
        #ifdef USE_INSTANCING_COLOR
          vC = instanceColor;
        #endif
        gl_Position = projectionMatrix * viewMatrix * world;
      }`,
    fragmentShader: /* glsl */ `
      uniform float uOpacity;
      varying vec3 vN; varying vec3 vV; varying vec3 vC;
      void main() {
        float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.4);
        vec3 col = vC * (0.06 + 0.85 * f);
        gl_FragColor = vec4(col * uOpacity, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}

class InstancedPair {
  constructor(parent, model, bodyMat, membraneMat, capacity = 256) {
    this.parent = parent;
    this.model = model;
    this.bodyMat = bodyMat;
    this.membraneMat = membraneMat;
    this.count = 0;
    this.capacity = 0;
    this.allocate(capacity);
  }

  allocate(capacity) {
    for (const m of [this.body, this.membrane]) {
      if (m) {
        this.parent.remove(m);
        m.dispose();
      }
    }
    this.capacity = capacity;
    const make = (geometry, material) => {
      if (!geometry) return null;
      const mesh = new THREE.InstancedMesh(geometry, material, capacity);
      mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(capacity * 3).fill(1), 3);
      mesh.instanceColor.setUsage(THREE.DynamicDrawUsage);
      mesh.frustumCulled = false;
      mesh.count = 0;
      this.parent.add(mesh);
      return mesh;
    };
    this.body = make(this.model.body, this.bodyMat);
    this.membrane = make(this.model.membrane, this.membraneMat);
    if (this.membrane) this.membrane.renderOrder = 2;
  }

  ensure(n) {
    if (n > this.capacity) this.allocate(Math.max(n, this.capacity * 2));
  }

  setCount(n) {
    this.count = n;
    if (this.body) this.body.count = n;
    if (this.membrane) this.membrane.count = n;
  }

  setMatrix(i, x, y, z, angle, scale) {
    const c = Math.cos(angle) * scale;
    const s = Math.sin(angle) * scale;
    for (const mesh of [this.body, this.membrane]) {
      if (!mesh) continue;
      const e = mesh.instanceMatrix.array;
      const o = i * 16;
      e[o] = c; e[o + 1] = 0; e[o + 2] = -s; e[o + 3] = 0;
      e[o + 4] = 0; e[o + 5] = scale; e[o + 6] = 0; e[o + 7] = 0;
      e[o + 8] = s; e[o + 9] = 0; e[o + 10] = c; e[o + 11] = 0;
      e[o + 12] = x; e[o + 13] = y; e[o + 14] = z; e[o + 15] = 1;
    }
  }

  flush(colors = false) {
    for (const mesh of [this.body, this.membrane]) {
      if (!mesh) continue;
      mesh.instanceMatrix.needsUpdate = true;
      if (colors) mesh.instanceColor.needsUpdate = true;
    }
  }
}

export class OrganismRenderer {
  constructor(stage, models, cellTypes) {
    this.stage = stage;
    this.group = new THREE.Group();
    stage.world.add(this.group);
    this.bodyMat = bodyMaterial(stage.uniforms);
    this.membraneMat = membraneMaterial();
    this.typeColors = cellTypes.map((c) => new THREE.Color(c.color));
    this.cells = CELL_MODELS.map((name) => new InstancedPair(this.group, models[name], this.bodyMat, this.membraneMat, 512));
    this.algae = new InstancedPair(this.group, models.algae, this.bodyMat, this.membraneMat, 1024);
    this.detritus = new InstancedPair(this.group, models.detritus, this.bodyMat, this.membraneMat, 256);
    this.colorMode = "type";
    this.strainColors = new Map(); // strain id -> THREE.Color (Gene Lab releases)
    this.selectedId = null;
    this.prev = null;
    this.cur = null;

    this.ring = new THREE.Mesh(
      new THREE.RingGeometry(1, 1.12, 64).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: 0x9ff8ee, transparent: true, opacity: 0.85, depthWrite: false }),
    );
    this.ring.visible = false;
    this.group.add(this.ring);
  }

  // ------------------------------------------------------------------ frames
  ingest(frame) {
    const now = performance.now();
    const N = frame.orgs.length / 7;
    const M = frame.cells.length / 6;
    const ids = frame.org_id;
    const index = new Map();
    for (let j = 0; j < N; j++) index.set(ids[j], j);
    const prevIdx = new Int32Array(N).fill(-1);
    if (this.cur) {
      for (let j = 0; j < N; j++) {
        const k = this.cur.index.get(ids[j]);
        if (k !== undefined) prevIdx[j] = k;
      }
    }
    // Cell offsets in the organism's own frame, so cells follow the interpolated body pose.
    const local = new Float32Array(M * 3);
    const byType = Array.from({ length: CELL_MODELS.length }, () => []);
    const O = frame.orgs;
    const C = frame.cells;
    for (let i = 0; i < M; i++) {
      const j = frame.cell_org[i];
      const ox = O[j * 7], oy = O[j * 7 + 1], oa = O[j * 7 + 2];
      const dx = C[i * 6] - ox, dy = C[i * 6 + 1] - oy;
      const ca = Math.cos(-oa), sa = Math.sin(-oa);
      local[i * 3] = ca * dx - sa * dy;
      local[i * 3 + 1] = sa * dx + ca * dy;
      local[i * 3 + 2] = C[i * 6 + 2] - oa;
      const t = C[i * 6 + 4] | 0;
      if (byType[t]) byType[t].push(i);
    }
    this.prev = this.cur;
    const dt = this.cur ? Math.min(250, Math.max(16, now - this.cur.time)) : 50;
    this.cur = { frame, N, M, index, prevIdx, local, byType, time: now, dt };
    this.pose = new Float32Array(N * 3);
    this.updateColors();
    this.updateFood(frame);
  }

  setColorMode(mode) {
    this.colorMode = mode;
    this.updateColors();
  }

  // Engineered strains glow pink, their unmodified controls cyan; everything else is dimmed.
  setStrains(strains) {
    this.strainColors = new Map(
      strains.map((s) => [s.id, new THREE.Color(s.kind === "engineered" ? 0xff4fa0 : 0x3fe0d0)]),
    );
    if (this.colorMode === "strain") this.updateColors();
  }

  setSelected(id) {
    this.selectedId = id;
    this.updateColors();
  }

  updateColors() {
    if (!this.cur) return;
    const { frame, byType } = this.cur;
    const C = frame.cells;
    const O = frame.orgs;
    const ids = frame.org_id;
    byType.forEach((list, t) => {
      const pair = this.cells[t];
      pair.ensure(list.length);
      pair.setCount(list.length);
      const mc = pair.membrane?.instanceColor.array;
      const bc = pair.body?.instanceColor.array;
      for (let k = 0; k < list.length; k++) {
        const i = list[k];
        const j = frame.cell_org[i];
        if (this.colorMode === "lineage") tmpColor.setHSL(C[i * 6 + 5], 0.75, 0.55);
        else if (this.colorMode === "energy") viridis(O[j * 7 + 3], tmpColor);
        else if (this.colorMode === "strain") {
          const sc = frame.org_strain ? this.strainColors.get(frame.org_strain[j]) : null;
          if (sc) tmpColor.copy(sc).multiplyScalar(1.6);
          else tmpColor.copy(this.typeColors[t]).multiplyScalar(0.18);
        } else tmpColor.copy(this.typeColors[t]);
        const selected = ids[j] === this.selectedId;
        const boost = selected ? 1.9 : 1.0;
        if (mc) {
          mc[k * 3] = tmpColor.r * boost;
          mc[k * 3 + 1] = tmpColor.g * boost;
          mc[k * 3 + 2] = tmpColor.b * boost;
        }
        if (bc) {
          const b = selected ? 1.35 : 1.0;
          bc[k * 3] = b; bc[k * 3 + 1] = b; bc[k * 3 + 2] = b;
        }
      }
      pair.flush(true);
    });
  }

  updateFood(frame) {
    const F = frame.food;
    const n = F.length / 4;
    let na = 0, nd = 0;
    for (let i = 0; i < n; i++) (F[i * 4 + 3] < 0.5 ? na++ : nd++);
    this.algae.ensure(na);
    this.detritus.ensure(nd);
    this.algae.setCount(na);
    this.detritus.setCount(nd);
    let ia = 0, id = 0;
    for (let i = 0; i < n; i++) {
      const x = F[i * 4], y = F[i * 4 + 1], e = F[i * 4 + 2];
      const r = 0.3 + 0.32 * Math.sqrt(Math.max(e, 0));
      const spin = (x * 12.9898 + y * 78.233) % (Math.PI * 2);
      if (F[i * 4 + 3] < 0.5) this.algae.setMatrix(ia++, x, -0.55, -y, spin, r);
      else this.detritus.setMatrix(id++, x, -0.75, -y, spin, r);
    }
    const ac = this.algae.membrane?.instanceColor.array;
    if (ac) for (let k = 0; k < na * 3; k += 3) { ac[k] = 0.35; ac[k + 1] = 0.85; ac[k + 2] = 0.3; }
    this.algae.flush(true);
    this.detritus.flush(true);
  }

  // ------------------------------------------------------------------ per display frame
  update(now) {
    if (!this.cur) return;
    const { frame, N, prevIdx, local, byType, time, dt } = this.cur;
    const alpha = Math.min(1, (now - time) / dt);
    const O = frame.orgs;
    const P = this.prev?.frame.orgs;
    const pose = this.pose;
    for (let j = 0; j < N; j++) {
      let x = O[j * 7], y = O[j * 7 + 1], a = O[j * 7 + 2];
      const k = prevIdx[j];
      if (P && k >= 0) {
        const px = P[k * 7], py = P[k * 7 + 1];
        if (Math.abs(px - x) + Math.abs(py - y) < 8) {
          let da = a - P[k * 7 + 2];
          da = Math.atan2(Math.sin(da), Math.cos(da));
          x = px + (x - px) * alpha;
          y = py + (y - py) * alpha;
          a = a - da * (1 - alpha);
        }
      }
      pose[j * 3] = x; pose[j * 3 + 1] = y; pose[j * 3 + 2] = a;
    }
    const t = now * 0.001;
    const ids = frame.org_id;
    const C = frame.cells;
    byType.forEach((list, ty) => {
      const pair = this.cells[ty];
      for (let k = 0; k < list.length; k++) {
        const i = list[k];
        const j = frame.cell_org[i];
        const ox = pose[j * 3], oy = pose[j * 3 + 1], oa = pose[j * 3 + 2];
        const lx = local[i * 3], ly = local[i * 3 + 1];
        const c = Math.cos(oa), s = Math.sin(oa);
        const wx = ox + c * lx - s * ly;
        const wy = oy + s * lx + c * ly;
        const bob = 0.18 * Math.sin(t * 1.3 + (ids[j] % 97) * 0.7);
        pair.setMatrix(k, wx, bob, -wy, oa + local[i * 3 + 2], C[i * 6 + 3]);
      }
      pair.flush(false);
    });
    this.updateRing(now);
  }

  updateRing(now) {
    if (this.selectedId == null || !this.cur) {
      this.ring.visible = false;
      return;
    }
    const j = this.cur.index.get(this.selectedId);
    if (j === undefined) {
      this.ring.visible = false;
      return;
    }
    const O = this.cur.frame.orgs;
    const cells = O[j * 7 + 6];
    const r = 2.2 + 1.3 * Math.sqrt(cells);
    const pulse = 1 + 0.06 * Math.sin(now * 0.006);
    this.ring.visible = true;
    this.ring.position.set(this.pose[j * 3], -1.1, -this.pose[j * 3 + 1]);
    this.ring.scale.setScalar(r * pulse);
  }

  poseOf(id) {
    if (!this.cur) return null;
    const j = this.cur.index.get(id);
    if (j === undefined) return null;
    return { x: this.pose[j * 3], y: this.pose[j * 3 + 1], angle: this.pose[j * 3 + 2] };
  }

  // Nearest organism to a point in simulation coordinates.
  pick(x, y, maxDist = 6) {
    if (!this.cur) return null;
    const { frame, N } = this.cur;
    const O = frame.orgs;
    let best = null;
    let bestD = Infinity;
    for (let j = 0; j < N; j++) {
      const dx = this.pose[j * 3] - x, dy = this.pose[j * 3 + 1] - y;
      const d = Math.hypot(dx, dy) - 1.2 * Math.sqrt(O[j * 7 + 6]);
      if (d < bestD) { bestD = d; best = j; }
    }
    if (best === null || bestD > maxDist) return null;
    return { id: frame.org_id[best], index: best, species: O[best * 7 + 5] };
  }

  // Nearest food particle (algae = 0, detritus = 1) to a point, if any is within reach.
  pickFood(x, y, maxDist = 2) {
    if (!this.cur) return null;
    const F = this.cur.frame.food;
    let best = null;
    let bestD = maxDist;
    for (let i = 0; i < F.length / 4; i++) {
      const r = 0.3 + 0.32 * Math.sqrt(Math.max(F[i * 4 + 2], 0));
      const d = Math.hypot(F[i * 4] - x, F[i * 4 + 1] - y) - r;
      if (d < bestD) {
        bestD = d;
        best = { kind: F[i * 4 + 3] < 0.5 ? 0 : 1, energy: F[i * 4 + 2] };
      }
    }
    return best;
  }

  setVisible(v) {
    this.group.visible = v;
  }

  // Remove from the scene. The model geometries are shared, so only per-renderer GPU data is freed.
  dispose() {
    this.stage.world.remove(this.group);
    this.group.traverse((o) => o.isInstancedMesh && o.dispose());
    this.bodyMat.dispose();
    this.membraneMat.dispose();
    this.ring.geometry.dispose();
    this.ring.material.dispose();
  }
}
