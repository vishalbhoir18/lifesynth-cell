// Loads the Blender-made glTF models and bakes them into instancing-friendly geometry.
//
// Contract with blender/build_models.py:
//  * objects named "membrane*" -> translucent membrane geometry (fresnel shader)
//  * objects named "flagellum*" -> opaque, animated with a travelling wave (aFlag = 1)
//  * "glass*" -> petri dish glass, "medium*" -> ignored (the field plane replaces it)
//  * everything else -> opaque body. Its material colour and emission are baked into
//    vertex attributes, so each cell type is ONE geometry and ONE draw call.
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export const CELL_MODELS = ["protocyte", "photocyte", "flagellocyte", "phagocyte", "oculocyte", "spinocyte", "lipocyte"];
export const OTHER_MODELS = ["algae", "detritus", "petri_dish"];

export async function loadModels(base = "./models/", onProgress = () => {}) {
  const loader = new GLTFLoader();
  const out = {};
  let done = 0;
  const all = [...CELL_MODELS, ...OTHER_MODELS];
  await Promise.all(
    all.map(async (name) => {
      try {
        const gltf = await loader.loadAsync(`${base}${name}.glb`);
        out[name] = bake(gltf.scene);
      } catch (err) {
        console.warn(`[models] ${name}.glb unavailable, using a procedural fallback`, err);
        out[name] = fallback(name);
      }
      onProgress(++done / all.length);
    }),
  );
  return out;
}

function sameIndexing(list) {
  if (list.every((g) => g.index) || list.every((g) => !g.index)) return list;
  return list.map((g) => (g.index ? g.toNonIndexed() : g));
}

function merge(list) {
  if (!list.length) return null;
  const g = mergeGeometries(sameIndexing(list), false);
  g.computeBoundingSphere();
  return g;
}

function bake(root) {
  root.updateMatrixWorld(true);
  const body = [];
  const membrane = [];
  const glass = [];
  let membraneColor = new THREE.Color(0.8, 0.9, 1.0);
  root.traverse((obj) => {
    if (!obj.isMesh) return;
    const name = (obj.name || obj.parent?.name || "").toLowerCase();
    if (name.startsWith("medium")) return;
    let g = obj.geometry.clone();
    g.applyMatrix4(obj.matrixWorld);
    for (const key of Object.keys(g.attributes)) {
      if (key !== "position" && key !== "normal") g.deleteAttribute(key);
    }
    if (!g.attributes.normal) g.computeVertexNormals();
    const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material;
    if (name.startsWith("membrane")) {
      membrane.push(g);
      if (mat?.color) membraneColor = mat.color.clone();
      return;
    }
    if (name.startsWith("glass")) {
      glass.push(g);
      return;
    }
    const color = mat?.color ? mat.color.clone() : new THREE.Color(1, 1, 1);
    const e = mat?.emissive ? mat.emissive.clone().multiplyScalar(mat.emissiveIntensity ?? 1) : new THREE.Color(0, 0, 0);
    const emit = Math.min(1.5, Math.max(e.r, e.g, e.b));
    const flag = name.startsWith("flagellum") ? 1 : 0;
    const n = g.attributes.position.count;
    const col = new Float32Array(n * 3);
    const em = new Float32Array(n).fill(emit);
    const fl = new Float32Array(n).fill(flag);
    for (let i = 0; i < n; i++) {
      col[i * 3] = color.r;
      col[i * 3 + 1] = color.g;
      col[i * 3 + 2] = color.b;
    }
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    g.setAttribute("aEmit", new THREE.BufferAttribute(em, 1));
    g.setAttribute("aFlag", new THREE.BufferAttribute(fl, 1));
    body.push(g);
  });
  return { body: merge(body), membrane: merge(membrane), glass: merge(glass), membraneColor, source: "blender" };
}

// Simple stand-ins so the app still works if the .glb files are missing.
function fallback(name) {
  const colors = {
    protocyte: 0xe8c48a, photocyte: 0x5fd16b, flagellocyte: 0x4fd1c5, phagocyte: 0xff6fa3,
    oculocyte: 0x6aa8ff, spinocyte: 0xb07cff, lipocyte: 0xffd166, algae: 0x58c84a, detritus: 0x8a3b2a,
  };
  if (name === "petri_dish") {
    const glass = new THREE.TorusGeometry(1.0, 0.006, 6, 160).rotateX(Math.PI / 2);
    return { body: null, membrane: null, glass, membraneColor: new THREE.Color(1, 1, 1), source: "fallback" };
  }
  const color = new THREE.Color(colors[name] ?? 0xffffff);
  const inner = new THREE.IcosahedronGeometry(0.72, 2).scale(1, 0.75, 1);
  const n = inner.attributes.position.count;
  inner.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3).map((_, i) => color.toArray()[i % 3] * 0.8), 3));
  inner.setAttribute("aEmit", new THREE.BufferAttribute(new Float32Array(n), 1));
  inner.setAttribute("aFlag", new THREE.BufferAttribute(new Float32Array(n), 1));
  const membrane = new THREE.IcosahedronGeometry(1.0, 3).scale(1, 0.8, 1);
  return { body: inner, membrane, glass: null, membraneColor: color, source: "fallback" };
}
