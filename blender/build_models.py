"""Procedurally model every organism part in Blender and export glTF (.glb) for the web frontend.

Run (Blender 4.2+ / 5.x):

    blender --background --factory-startup --python blender/build_models.py -- \
        --out frontend/public/models --blend blender/lifesynth_models.blend [--render docs/images]

Conventions, which are also the contract with ``frontend/src/render/models.js``:

* 1 Blender unit = 1 cell radius. Every cell model is centred on the origin.
* The organism's heading is **+X**, and **+Z** is up out of the dish. glTF export turns this
  into three.js +X forward and +Y up.
* Each cell model has two kinds of parts:
    - objects whose name starts with ``membrane`` are drawn as a translucent, glowing
      cell membrane (fresnel shader),
    - everything else is drawn opaque. Its material base colour (and emission) is baked
      into vertex colours, so a whole cell type renders in one draw call.
* Objects whose name starts with ``flagellum`` should extend along -X beyond x = -0.9.
  The frontend animates them with a travelling wave, as a beating flagellum would.

To add a model, write a ``build_<name>(scene_builder)`` function and register it in
``MODEL_BUILDERS``. Keep it procedural so anyone can regenerate and review it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

# --------------------------------------------------------------------------- materials


def _set_input(node, names, value):
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return True
    return False


def material(name, color, roughness=0.45, metallic=0.0, emission=None, emission_strength=0.0, alpha=1.0,
             transmission=0.0, coat=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:  # noqa: BLE001 - always on in newer Blender versions
        pass
    nodes = m.node_tree.nodes
    bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    rgba = (*color, 1.0)
    _set_input(bsdf, ["Base Color"], rgba)
    _set_input(bsdf, ["Roughness"], roughness)
    _set_input(bsdf, ["Metallic"], metallic)
    _set_input(bsdf, ["Alpha"], alpha)
    _set_input(bsdf, ["Transmission Weight", "Transmission"], transmission)
    _set_input(bsdf, ["Coat Weight", "Clearcoat"], coat)
    if emission is not None:
        _set_input(bsdf, ["Emission Color", "Emission"], (*emission, 1.0))
        _set_input(bsdf, ["Emission Strength"], emission_strength)
    if alpha < 1.0:
        for attr, value in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try:
                setattr(m, attr, value)
                break
            except Exception:  # noqa: BLE001
                continue
    m.diffuse_color = (*color, alpha)
    return m


def hex_rgb(h):
    h = h.lstrip("#")
    srgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    # Blender colours are linear.
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


# --------------------------------------------------------------------------- geometry helpers


class Part:
    """Accumulates geometry for one object (one material) using bmesh."""

    def __init__(self, name, mat):
        self.name = name
        self.mat = mat
        self.bm = bmesh.new()

    def sphere(self, center=(0, 0, 0), radius=1.0, scale=(1, 1, 1), subdiv=3, wobble=0.0, freq=2.0, seed=0.0,
               rot=None):
        m = Matrix.Translation(center)
        if rot is not None:
            m = m @ rot
        m = m @ Matrix.Diagonal((*scale, 1.0))
        res = bmesh.ops.create_icosphere(self.bm, subdivisions=subdiv, radius=radius, matrix=m, calc_uvs=False)
        if wobble:
            c = Vector(center)
            for v in res["verts"]:
                d = v.co - c
                if d.length > 1e-9:
                    n = noise.noise(d * freq + Vector((seed, seed * 0.7, seed * 1.3)))
                    v.co = c + d * (1.0 + wobble * n)
        return res["verts"]

    def cone(self, base, direction, length, radius, tip_radius=0.0, segments=10):
        direction = Vector(direction).normalized()
        rot = direction.to_track_quat("Z", "Y").to_matrix().to_4x4()
        center = Vector(base) + direction * (length / 2.0)
        m = Matrix.Translation(center) @ rot
        bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segments, radius1=radius,
                              radius2=tip_radius, depth=length, matrix=m, calc_uvs=False)

    def tube(self, points, radii, segments=8):
        """A swept tube through ``points`` (list of Vector) with per-point radius."""
        pts = [Vector(p) for p in points]
        rings = []
        prev_normal = None
        for i, p in enumerate(pts):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((0, 1, 0))
            normal = t.cross(ref).normalized() if prev_normal is None else (t.cross(prev_normal.cross(t))).normalized()
            prev_normal = normal
            binormal = t.cross(normal).normalized()
            ring = []
            for s in range(segments):
                a = 2 * math.pi * s / segments
                ring.append(self.bm.verts.new(p + radii[i] * (math.cos(a) * normal + math.sin(a) * binormal)))
            rings.append(ring)
        for r0, r1 in zip(rings[:-1], rings[1:], strict=True):
            for s in range(segments):
                self.bm.faces.new((r0[s], r0[(s + 1) % segments], r1[(s + 1) % segments], r1[s]))
        self.bm.faces.new(list(reversed(rings[0])))
        self.bm.faces.new(rings[-1])

    def to_object(self, collection):
        for f in self.bm.faces:
            f.smooth = True
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        me.materials.append(self.mat)
        obj = bpy.data.objects.new(self.name, me)
        collection.objects.link(obj)
        return obj


class ModelBuilder:
    def __init__(self, name):
        self.name = name
        self.collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(self.collection)
        self.parts: dict[str, Part] = {}

    def part(self, name, mat) -> Part:
        if name not in self.parts:
            self.parts[name] = Part(f"{name}", mat)
        return self.parts[name]

    def finish(self):
        return [p.to_object(self.collection) for p in self.parts.values()]


def membrane(mb: ModelBuilder, color, scale=(1.0, 1.0, 0.8), wobble=0.04, seed=1.0, alpha=0.28):
    mat = material(f"membrane_{mb.name}", color, roughness=0.08, alpha=alpha, transmission=0.8, coat=0.6)
    mb.part("membrane", mat).sphere(radius=1.0, scale=scale, subdiv=4, wobble=wobble, freq=1.6, seed=seed)


def nucleus(mb: ModelBuilder, center=(-0.15, 0.12, 0.05), radius=0.3):
    mb.part("nucleus", material("nucleus", hex_rgb("#7b5ea7"), roughness=0.4)).sphere(center, radius, subdiv=3,
                                                                                      wobble=0.05, seed=4.0)
    mb.part("nucleolus", material("nucleolus", hex_rgb("#3d2463"), roughness=0.5)).sphere(
        (center[0] + 0.08, center[1] - 0.05, center[2] + 0.12), radius * 0.38, subdiv=2)


def scatter(rng, n, rmax, z=0.45):
    out = []
    while len(out) < n:
        p = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-z, z)))
        if p.length < rmax:
            out.append(p)
    return out


def flagellum(mb: ModelBuilder, color, start=-0.92, length=2.7, radius=0.075, waves=1.25, amp=0.22, y0=0.0,
              name="flagellum"):
    pts, radii = [], []
    n = 40
    for i in range(n + 1):
        t = i / n
        x = start - t * length
        y = y0 + amp * t * math.sin(2 * math.pi * waves * t)
        pts.append((x, y, 0.0))
        radii.append(radius * (1.0 - 0.7 * t))
    mb.part(name, material(f"{name}_{mb.name}", color, roughness=0.35)).tube(pts, radii, segments=8)


# --------------------------------------------------------------------------- cell types


def build_protocyte(mb: ModelBuilder):
    rng = random.Random(10)
    amber = hex_rgb("#e8c48a")
    membrane(mb, amber, seed=2.0)
    mb.part("cytoplasm", material("cytoplasm_protocyte", hex_rgb("#c89a5a"), roughness=0.6)).sphere(
        radius=0.8, scale=(1, 1, 0.72), subdiv=3, wobble=0.06, seed=3.0)
    nucleus(mb)
    ves = mb.part("vesicles", material("vesicle_amber", hex_rgb("#fff0c8"), roughness=0.2))
    for p in scatter(rng, 7, 0.65):
        ves.sphere(p, rng.uniform(0.05, 0.1), subdiv=1)
    chl = mb.part("plastid", material("plastid_small", hex_rgb("#8fbf4a"), roughness=0.5))
    for p in scatter(rng, 3, 0.55):
        chl.sphere(p, 0.11, scale=(1.4, 0.8, 0.7), subdiv=2)
    flagellum(mb, hex_rgb("#f3d9a8"), length=1.6, radius=0.05, amp=0.15)


def build_photocyte(mb: ModelBuilder):
    rng = random.Random(11)
    green = hex_rgb("#5fd16b")
    membrane(mb, green, seed=5.0)
    mb.part("cytoplasm", material("cytoplasm_photocyte", hex_rgb("#bfe8b0"), roughness=0.6)).sphere(
        radius=0.78, scale=(1, 1, 0.7), subdiv=3, wobble=0.05, seed=6.0)
    chl = mb.part("chloroplast", material("chloroplast", hex_rgb("#1f8a2e"), roughness=0.45,
                                          emission=hex_rgb("#2bd14a"), emission_strength=0.4))
    for p in scatter(rng, 13, 0.7):
        rot = Matrix.Rotation(rng.uniform(0, math.pi), 4, "Z")
        chl.sphere(p, 0.15, scale=(1.5, 0.75, 0.55), subdiv=2, rot=rot)
    mb.part("pyrenoid", material("pyrenoid", hex_rgb("#d8f070"), roughness=0.3)).sphere((0.05, -0.05, 0.05), 0.2,
                                                                                        subdiv=2)
    nucleus(mb, center=(-0.35, 0.25, 0.0), radius=0.2)


def build_flagellocyte(mb: ModelBuilder):
    rng = random.Random(12)
    teal = hex_rgb("#4fd1c5")
    membrane(mb, teal, scale=(1.12, 0.85, 0.78), seed=7.0)
    mb.part("cytoplasm", material("cytoplasm_flagellocyte", hex_rgb("#a8ece4"), roughness=0.6)).sphere(
        radius=0.75, scale=(1.1, 0.82, 0.7), subdiv=3, wobble=0.04, seed=8.0)
    mito = mb.part("mitochondria", material("mitochondrion", hex_rgb("#e86a4a"), roughness=0.5))
    for p in scatter(rng, 6, 0.6):
        rot = Matrix.Rotation(rng.uniform(0, math.pi), 4, "Z")
        mito.sphere(Vector((p.x * 0.6 - 0.25, p.y, p.z)), 0.1, scale=(2.0, 0.8, 0.8), subdiv=2, rot=rot)
    mb.part("basal_body", material("basal_body", hex_rgb("#2a7f78"), roughness=0.4)).cone(
        (-0.95, 0, 0), (1, 0, 0), 0.3, 0.12, 0.08)
    nucleus(mb, center=(0.3, 0.0, 0.05), radius=0.24)
    flagellum(mb, hex_rgb("#c6fff8"), start=-0.95, length=2.8, radius=0.085, amp=0.3)


def build_phagocyte(mb: ModelBuilder):
    rng = random.Random(13)
    pink = hex_rgb("#ff6fa3")
    mat = material("membrane_phagocyte", pink, roughness=0.08, alpha=0.28, transmission=0.8, coat=0.6)
    verts = mb.part("membrane", mat).sphere(radius=1.0, scale=(1, 1, 0.8), subdiv=4, wobble=0.04, seed=9.0)
    # Oral groove (cytostome): push the front of the membrane inwards.
    for v in verts:
        if v.co.x > 0.55:
            d = math.hypot(v.co.y, v.co.z)
            if d < 0.45:
                v.co.x -= 0.35 * (1 - d / 0.45) ** 1.5
    mb.part("cytoplasm", material("cytoplasm_phagocyte", hex_rgb("#f5b8cf"), roughness=0.6)).sphere(
        (-0.08, 0, 0), 0.74, scale=(0.95, 1, 0.7), subdiv=3, wobble=0.05, seed=10.0)
    vac = mb.part("food_vacuoles", material("food_vacuole", hex_rgb("#7a3b52"), roughness=0.35))
    for p in scatter(rng, 4, 0.5):
        vac.sphere(Vector((p.x - 0.15, p.y, p.z)), rng.uniform(0.12, 0.2), subdiv=2)
    lys = mb.part("lysosomes", material("lysosome", hex_rgb("#ff2d55"), roughness=0.3, emission=hex_rgb("#ff2d55"),
                                        emission_strength=0.6))
    for p in scatter(rng, 8, 0.65):
        lys.sphere(p, 0.05, subdiv=1)
    cilia = mb.part("cilia", material("cilia", hex_rgb("#ffd0e2"), roughness=0.4))
    for k in range(14):
        a = 2 * math.pi * k / 14
        base = Vector((0.78, 0.42 * math.cos(a), 0.34 * math.sin(a)))
        direction = Vector((0.9, 0.5 * math.cos(a), 0.4 * math.sin(a)))
        cilia.cone(base, direction, 0.32, 0.03, 0.0, segments=6)
    nucleus(mb, center=(-0.45, -0.2, 0.05), radius=0.22)


def build_oculocyte(mb: ModelBuilder):
    rng = random.Random(14)
    blue = hex_rgb("#6aa8ff")
    membrane(mb, blue, seed=11.0)
    mb.part("cytoplasm", material("cytoplasm_oculocyte", hex_rgb("#bcd6ff"), roughness=0.6)).sphere(
        radius=0.76, scale=(1, 1, 0.7), subdiv=3, wobble=0.05, seed=12.0)
    eye = mb.part("eyespot", material("eyespot", hex_rgb("#ff4a1c"), roughness=0.3, emission=hex_rgb("#ff5a1c"),
                                      emission_strength=1.5))
    for k in range(22):  # stigma: a plate of carotenoid granules
        y = rng.uniform(-0.3, 0.3)
        z = rng.uniform(-0.25, 0.25)
        if y * y + z * z < 0.09:
            eye.sphere((0.66 - 0.05 * (y * y + z * z) * 4, y, z), 0.06, subdiv=1)
    mb.part("lens", material("lens", hex_rgb("#e6f3ff"), roughness=0.05, alpha=0.55, transmission=0.9)).sphere(
        (0.9, 0, 0), 0.32, scale=(0.55, 1, 0.9), subdiv=3)
    ant = mb.part("antennae", material("antenna", hex_rgb("#d5e6ff"), roughness=0.4))
    for side in (-1, 1):
        pts = [(0.75 + 0.5 * t, side * (0.45 + 0.35 * t), 0.25 * t * (1 - t)) for t in [i / 12 for i in range(13)]]
        ant.tube(pts, [0.035 * (1 - 0.6 * i / 12) for i in range(13)], segments=6)
    nucleus(mb, center=(-0.35, 0.1, 0.0), radius=0.24)


def build_spinocyte(mb: ModelBuilder):
    rng = random.Random(15)
    purple = hex_rgb("#b07cff")
    membrane(mb, purple, seed=13.0)
    mb.part("cytoplasm", material("cytoplasm_spinocyte", hex_rgb("#d9c2ff"), roughness=0.6)).sphere(
        radius=0.76, scale=(1, 1, 0.7), subdiv=3, wobble=0.05, seed=14.0)
    spines = mb.part("spines", material("spine", hex_rgb("#4b2a86"), roughness=0.25, metallic=0.2))
    for k in range(11):
        a = 2 * math.pi * k / 11 + rng.uniform(-0.12, 0.12)
        el = rng.uniform(-0.35, 0.55)
        d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
        spines.cone(d * 0.82, d, rng.uniform(0.75, 1.0), 0.13, 0.0, segments=10)
    ext = mb.part("extrusomes", material("extrusome", hex_rgb("#7b4fd1"), roughness=0.4))
    for p in scatter(rng, 12, 0.62):
        rot = Matrix.Rotation(rng.uniform(0, math.pi), 4, "Z")
        ext.sphere(p, 0.06, scale=(2.4, 0.7, 0.7), subdiv=1, rot=rot)
    nucleus(mb, center=(0.0, 0.0, 0.05), radius=0.24)


def build_lipocyte(mb: ModelBuilder):
    rng = random.Random(16)
    gold = hex_rgb("#ffd166")
    membrane(mb, gold, seed=15.0)
    mb.part("lipid", material("lipid_droplet", hex_rgb("#ffcf3f"), roughness=0.08, coat=1.0,
                              emission=hex_rgb("#ffb000"), emission_strength=0.25)).sphere(
        (0.08, -0.04, 0.0), 0.6, scale=(1, 1, 0.85), subdiv=3)
    small = mb.part("lipid_small", material("lipid_small", hex_rgb("#ffe08a"), roughness=0.1, coat=1.0))
    for p in scatter(rng, 6, 0.7):
        if (p - Vector((0.08, -0.04, 0))).length > 0.68:
            small.sphere(p, rng.uniform(0.08, 0.14), subdiv=2)
    nucleus(mb, center=(-0.6, 0.4, 0.0), radius=0.2)  # pushed aside, like a signet-ring adipocyte


# --------------------------------------------------------------------------- food and environment


def build_algae(mb: ModelBuilder):
    """A Chlorella-like colony of small green cells in a jelly envelope (normalised to radius 1)."""
    rng = random.Random(20)
    mb.part("membrane", material("membrane_algae", hex_rgb("#9be86f"), roughness=0.2, alpha=0.3,
                                 transmission=0.6)).sphere(radius=1.0, scale=(1, 1, 0.7), subdiv=3, wobble=0.08,
                                                           seed=21.0)
    cells = mb.part("algal_cells", material("algal_cell", hex_rgb("#3fae3a"), roughness=0.4,
                                            emission=hex_rgb("#4fd84a"), emission_strength=0.35))
    for k in range(6):
        a = 2 * math.pi * k / 6 + rng.uniform(-0.2, 0.2)
        r = 0.45 if k else 0.0
        cells.sphere((r * math.cos(a), r * math.sin(a), rng.uniform(-0.1, 0.1)), rng.uniform(0.32, 0.4), subdiv=2,
                     wobble=0.05, seed=k)
    dots = mb.part("starch", material("starch", hex_rgb("#e6ff9a"), roughness=0.3))
    for p in scatter(rng, 9, 0.75, z=0.3):
        dots.sphere(p, 0.07, subdiv=1)


def build_detritus(mb: ModelBuilder):
    """Organic debris left by a dead organism (normalised to radius 1)."""
    rng = random.Random(30)
    mb.part("chunk", material("detritus", hex_rgb("#8a3b2a"), roughness=0.85)).sphere(
        radius=0.85, scale=(1.1, 0.9, 0.6), subdiv=3, wobble=0.35, freq=2.6, seed=31.0)
    bits = mb.part("bits", material("detritus_bits", hex_rgb("#c46a4a"), roughness=0.8))
    for k in range(5):
        a = rng.uniform(0, 2 * math.pi)
        bits.sphere((0.85 * math.cos(a), 0.85 * math.sin(a), rng.uniform(-0.2, 0.2)), rng.uniform(0.12, 0.22),
                    subdiv=1, wobble=0.3, seed=k + 40)


def build_petri_dish(mb: ModelBuilder):
    """Unit-radius glass dish (rim at r = 1); the frontend scales it to the world radius."""
    glass = material("glass", (0.85, 0.93, 1.0), roughness=0.05, alpha=0.18, transmission=1.0)
    rim = mb.part("glass", glass)
    n = 160
    pts_outer = []
    # Wall: a thin swept tube along the rim plus a low cylinder made of rings.
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        pts_outer.append((1.012 * math.cos(a), 1.012 * math.sin(a), 0.0))
    for z, r in ((0.0, 0.006), (0.025, 0.006), (0.05, 0.007)):
        rim.tube([(x, y, z) for x, y, _ in pts_outer], [r] * len(pts_outer), segments=6)
    # Base plate.
    bm = rim.bm
    ring = [bm.verts.new((1.012 * math.cos(2 * math.pi * i / n), 1.012 * math.sin(2 * math.pi * i / n), -0.012))
            for i in range(n)]
    bm.faces.new(ring)
    medium = material("medium", hex_rgb("#0b2a3a"), roughness=0.6, alpha=0.9)
    disc = mb.part("medium", medium)
    ring2 = [disc.bm.verts.new((1.0 * math.cos(2 * math.pi * i / n), 1.0 * math.sin(2 * math.pi * i / n), -0.004))
             for i in range(n)]
    disc.bm.faces.new(ring2)


MODEL_BUILDERS = {
    "protocyte": build_protocyte,
    "photocyte": build_photocyte,
    "flagellocyte": build_flagellocyte,
    "phagocyte": build_phagocyte,
    "oculocyte": build_oculocyte,
    "spinocyte": build_spinocyte,
    "lipocyte": build_lipocyte,
    "algae": build_algae,
    "detritus": build_detritus,
    "petri_dish": build_petri_dish,
}

# --------------------------------------------------------------------------- export


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export_glb(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    kwargs = dict(filepath=path, export_format="GLB", use_selection=True, export_apply=True, export_yup=True)
    try:
        bpy.ops.export_scene.gltf(**kwargs, export_materials="EXPORT")
    except TypeError:
        bpy.ops.export_scene.gltf(**kwargs)


def build_all(out_dir):
    built = {}
    for name, fn in MODEL_BUILDERS.items():
        mb = ModelBuilder(name)
        fn(mb)
        objs = mb.finish()
        export_glb(objs, os.path.join(out_dir, f"{name}.glb"))
        built[name] = objs
        print(f"[lifesynth] exported {name}.glb ({sum(len(o.data.vertices) for o in objs)} vertices)")
    return built


def layout_for_blend(built):
    """Spread the models out so the .blend file is pleasant to browse."""
    x = 0.0
    for name, objs in built.items():
        if name == "petri_dish":
            for o in objs:
                o.scale = (12, 12, 12)
                o.location = (0, -14, -1.2)
            continue
        for o in objs:
            o.location.x += x
        x += 3.2 if name != "flagellocyte" else 4.5


# --------------------------------------------------------------------------- renders


def _engine(scene, prefer_cycles=False):
    for eng in (["CYCLES"] if prefer_cycles else []) + ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"]:
        try:
            scene.render.engine = eng
            return eng
        except TypeError:
            continue
    return scene.render.engine


def setup_render(scene, res=(1600, 900), samples=48):
    eng = _engine(scene, prefer_cycles=True)
    if eng == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        try:
            scene.cycles.device = "CPU"
        except Exception:  # noqa: BLE001
            pass
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.film_transparent = False
    world = bpy.data.worlds.new("lab")
    scene.world = world
    try:
        world.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.004, 0.012, 0.02, 1.0)
    bg.inputs[1].default_value = 1.0
    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        scene.view_settings.view_transform = "Filmic"


def add_light(name, kind, loc, energy, color=(1, 1, 1), size=5.0, rot=(0, 0, 0)):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if hasattr(data, "size"):
        data.size = size
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_camera(loc, target, lens=50):
    cam = bpy.data.cameras.new("cam")
    cam.lens = lens
    obj = bpy.data.objects.new("cam", cam)
    obj.location = loc
    direction = Vector(target) - Vector(loc)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    return obj


def instance_model(source_objs, loc, rot_z=0.0, scale=1.0, collection=None):
    collection = collection or bpy.context.scene.collection
    out = []
    for o in source_objs:
        dup = o.copy()
        dup.data = o.data
        dup.location = Vector(loc)
        dup.rotation_euler = (0, 0, rot_z)
        dup.scale = (scale, scale, scale)
        dup.hide_render = False
        collection.objects.link(dup)
        out.append(dup)
    return out


def render_previews(built, out_dir, archetypes_path):
    scene = bpy.context.scene
    # Hide the browsing layout.
    for objs in built.values():
        for o in objs:
            o.hide_render = True
    setup_render(scene)
    showcase = bpy.data.collections.new("showcase")
    scene.collection.children.link(showcase)
    floor_mat = material("floor", hex_rgb("#06202c"), roughness=0.7)
    fp = Part("floor", floor_mat)
    bmesh.ops.create_grid(fp.bm, x_segments=1, y_segments=1, size=80, matrix=Matrix.Translation((0, 0, -1.1)))
    fp.to_object(showcase)
    add_light("key", "AREA", (6, -10, 14), 4200, (0.85, 0.95, 1.0), size=12, rot=(math.radians(35), 0, math.radians(20)))
    add_light("rim", "AREA", (-12, 12, 6), 1200, (0.4, 0.8, 1.0), size=10, rot=(math.radians(-60), 0, math.radians(-135)))
    add_light("fill", "POINT", (0, -4, 9), 900, (1.0, 0.85, 0.7))

    # 1) Cell-type gallery.
    names = ["protocyte", "photocyte", "flagellocyte", "phagocyte", "oculocyte", "spinocyte", "lipocyte"]
    label_mat = material("label", (0.85, 0.95, 1.0), roughness=0.5, emission=(0.7, 0.9, 1.0), emission_strength=1.2)
    for k, name in enumerate(names):
        x = (k - 3) * 4.3
        instance_model(built[name], (x, 0, 0), rot_z=math.radians(15), collection=showcase)
        curve = bpy.data.curves.new(f"label_{name}", "FONT")
        curve.body = name.capitalize()
        curve.align_x = "CENTER"
        curve.size = 0.62
        txt = bpy.data.objects.new(f"label_{name}", curve)
        txt.location = (x, -2.35, -1.05)
        txt.data.materials.append(label_mat)
        showcase.objects.link(txt)
    cam = add_camera((0, -23.0, 11.0), (0, 0.4, -0.6), lens=30)
    scene.render.filepath = os.path.join(out_dir, "cell_types.png")
    bpy.ops.render.render(write_still=True)
    print("[lifesynth] rendered cell_types.png")
    for o in list(showcase.objects):
        if o.name.startswith("floor"):
            continue
        bpy.data.objects.remove(o)

    # 2) Archetype line-up assembled from the simulation's body plans.
    if archetypes_path and os.path.exists(archetypes_path):
        data = json.load(open(archetypes_path, encoding="utf-8"))
        keys = [c["key"] for c in data["cell_types"]]
        spacing = data.get("cell_spacing", 1.84)
        archs = data["archetypes"]
        cols = 3
        for idx, arch in enumerate(archs):
            size = arch["traits"].get("size", 1.0)
            cx = ((idx % cols) - 1) * 11.0
            cy = (0.5 - idx // cols) * 9.5
            xy = []
            for c in arch["cells"]:
                q, r = c["hex"]
                xy.append(((q + 0.5 * r) * spacing * size, (r * math.sqrt(3) / 2) * spacing * size))
            mx = sum(p[0] for p in xy) / len(xy)
            my = sum(p[1] for p in xy) / len(xy)
            heading = math.radians(20)
            ch, sh = math.cos(heading), math.sin(heading)
            for c, (x, y) in zip(arch["cells"], xy, strict=True):
                x, y = x - mx, y - my
                wx, wy = cx + ch * x - sh * y, cy + sh * x + ch * y
                key = keys[c["type"]]
                rot = heading if key == "flagellocyte" else math.atan2(wy - cy, wx - cx) if (x * x + y * y) > 0.1 else heading
                instance_model(built[key], (wx, wy, 0), rot_z=rot, scale=size, collection=showcase)
        cam.location = (0, -30, 26)
        direction = Vector((0, 0, -1)) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = 38
        scene.render.filepath = os.path.join(out_dir, "archetypes.png")
        bpy.ops.render.render(write_still=True)
        print("[lifesynth] rendered archetypes.png")


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="frontend/public/models")
    ap.add_argument("--blend", default="blender/lifesynth_models.blend")
    ap.add_argument("--render", default="", help="directory for preview renders (optional)")
    ap.add_argument("--archetypes", default="blender/archetypes.json")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    reset_scene()
    built = build_all(os.path.abspath(args.out))
    layout_for_blend(built)
    if args.blend:
        os.makedirs(os.path.dirname(os.path.abspath(args.blend)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.blend))
        print(f"[lifesynth] saved {args.blend}")
    if args.render:
        os.makedirs(args.render, exist_ok=True)
        # Undo the browsing layout offsets for clean instancing.
        x = 0.0
        for name, objs in built.items():
            if name == "petri_dish":
                continue
            for o in objs:
                o.location.x -= x
            x += 3.2 if name != "flagellocyte" else 4.5
        render_previews(built, os.path.abspath(args.render), os.path.abspath(args.archetypes))


if __name__ == "__main__":
    main()
