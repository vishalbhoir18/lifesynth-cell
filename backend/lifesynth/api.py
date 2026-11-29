"""Transport-independent API over a :class:`~lifesynth.world.World`.

The FastAPI server (``server.py``) and the in-browser Pyodide worker
(``frontend/src/net/worker.js``) both call these functions, so the two transports
always behave the same. Every function takes the world as its first argument and
returns plain JSON-serialisable data.
"""

from __future__ import annotations

import numpy as np

from . import __version__, brain, celltypes, genome, presets, vcell
from .celltypes import CELL_TYPES, FEED, LIPOCYTE, PHOTO
from .genome import TRAITS, decode_traits
from .lenia import Lab

ROLES = ["autotroph", "herbivore", "omnivore", "carnivore"]


def describe(world) -> dict:
    return {
        "version": __version__,
        "cell_types": celltypes.describe(),
        "brain": brain.describe(),
        "genome": genome.describe(),
        "presets": presets.describe(),
        "config": world.cfg.schema(),
        "lab": Lab.describe(),
        "roles": ROLES,
    }


def summary(world) -> dict:
    return world.summary()


def _round(a, nd: int = 3):
    return np.round(np.asarray(a, dtype=np.float64), nd).tolist()


def organism_detail(world, org_id: int) -> dict | None:
    O = world.orgs
    i = O.index_of(int(org_id))
    if i is None:
        return None
    cfg = world.cfg
    tr = decode_traits(O.traits[i : i + 1])
    traits = {t.name: float(tr[t.name][0]) for t in TRAITS}
    area = traits["size"] ** 2
    n = int(O.n_cells[i])
    ct = O.cell_type[i].astype(np.int64)
    storage = (cfg.cell_storage * n + cfg.lipocyte_storage * int((ct == LIPOCYTE).sum())) * area
    photo = float(PHOTO[ct].sum())
    feed = float(FEED[ct].sum())
    role = world.trophic_roles()[i]
    sp = world.species.species.get(int(O.species[i]))
    lineage = []
    s = sp
    while s is not None and len(lineage) < 64:
        lineage.append({"id": s.id, "name": s.name, "born": s.born})
        s = world.species.species.get(s.parent) if s.parent > 0 else None
    w_ih, w_hh, b_h, w_ho, b_o = brain.unpack(O.brain[i : i + 1])
    bp_len = int(O.bp_len[i])
    strain = None
    if int(O.strain[i]) > 0 and int(O.strain[i]) in world.strains:
        s = world.strains[int(O.strain[i])]
        strain = {"id": s["id"], "name": s["name"], "kind": s["kind"],
                  "multipliers": dict(zip(vcell.ECO_KEYS, [float(v) for v in O.vmult[i]], strict=True))}
    return {
        "id": int(O.id[i]),
        "strain": strain,
        "species": sp.summary() if sp else None,
        "lineage": lineage,
        "role": ROLES[int(role)],
        "position": _round(O.pos[i], 2),
        "angle": round(float(O.angle[i]), 3),
        "age": int(O.age[i]),
        "generation": int(O.generation[i]),
        "parent": int(O.parent[i]),
        "children": int(O.children[i]),
        "kills": int(O.kills[i]),
        "energy": round(float(O.energy[i]), 3),
        "storage": round(float(storage), 3),
        "health": round(float(O.health[i]), 3),
        "eaten_plant": round(float(O.eaten_plant[i]), 2),
        "eaten_meat": round(float(O.eaten_meat[i]), 2),
        "photosynthesised": round(float(O.photosynth[i]), 2),
        "capacities": {"photosynthesis": photo, "feeding": feed},
        "traits": {k: round(v, 4) for k, v in traits.items()},
        "traits_normalised": _round(O.traits[i], 4),
        "cells": [
            {"type": int(O.cell_type[i, k]), "hex": O.cell_hex[i, k].tolist(), "local": _round(O.cell_local[i, k], 3)}
            for k in range(n)
        ],
        "body_plan": [
            {"type": int(O.bp_type[i, k]), "parent": int(O.bp_parent[i, k]), "dir": int(O.bp_dir[i, k])}
            for k in range(bp_len)
        ],
        "brain": {
            "w_ih": _round(w_ih[0]),
            "w_hh": _round(w_hh[0]),
            "b_h": _round(b_h[0]),
            "w_ho": _round(w_ho[0]),
            "b_o": _round(b_o[0]),
            "inputs": _round(O.inputs[i]),
            "hidden": _round(O.hidden[i]),
            "outputs": _round(O.outputs[i]),
        },
    }


def species_list(world, alive_only: bool = False) -> list[dict]:
    items = [s.summary() for s in world.species.species.values() if (s.count > 0 or not alive_only)]
    return sorted(items, key=lambda d: -d["count"])


def phylogeny(world, min_peak: int = 3) -> dict:
    return {"tick": world.tick, "nodes": world.species.tree(min_peak=min_peak)}


def history(world, since: int = -1, limit: int = 2000) -> list[dict]:
    rows = [h for h in world.history if h["tick"] > since]
    return rows[-limit:]


def events(world, since: int = 0) -> list[dict]:
    return [e for e in world.events if e["seq"] > since]


def apply_config(world, changes: dict) -> dict:
    return world.cfg.update(changes, live_only=True)


def spawn(world, kind: str, x: float, y: float, count: int = 1) -> dict:
    """Drop organisms or food at (x, y). The matter is taken from dissolved nutrients, so biomass stays conserved."""
    count = int(np.clip(count, 1, 50))
    R = world.cfg.dish_radius
    r = float(np.hypot(x, y))
    if r > R - 3:
        x, y = x * (R - 3) / r, y * (R - 3) / r
    jitter = world.rng.normal(0, 2.5 + count**0.5, (count, 2))
    pos = np.array([[x, y]]) + jitter
    rr = np.hypot(pos[:, 0], pos[:, 1])
    pos *= np.where(rr > R - 3, (R - 3) / np.maximum(rr, 1e-9), 1.0)[:, None]
    if kind in ("algae", "meat"):
        energy = np.full(count, 1.5)
        taken = world.env.take_uniform(float(energy.sum()))
        if taken < 1e-6:
            raise ValueError("no dissolved nutrients left")
        energy *= taken / energy.sum()
        world.add_food(pos, energy, 0 if kind == "algae" else 1)
        return {"spawned": count, "kind": kind}
    if kind not in presets.ARCHETYPES:
        raise ValueError(f"unknown spawn kind '{kind}'")
    ids = presets.seed_archetype(world, kind, count, pos=pos)
    world.log_event("intervention", f"A visitor introduced {count} x {presets.ARCHETYPES[kind].name}.",
                    archetype=kind)
    return {"spawned": len(ids), "kind": kind, "ids": ids.tolist()}


def nutrient_pulse(world, amount: float) -> dict:
    """Add (or remove, if negative) dissolved matter: a eutrophication / starvation experiment."""
    amount = float(np.clip(amount, -0.9 * world.env.nutrients.sum(), 20000))
    if amount >= 0:
        world.env.add_uniform(amount)
    else:
        amount = -world.env.take_uniform(-amount)
    world.expected_biomass += amount
    world.log_event("intervention", f"Nutrient pulse of {amount:+.0f} biomass units.", amount=amount)
    return {"amount": amount, "expected_biomass": world.expected_biomass}


def cell_type_names() -> list[str]:
    return [c.name for c in CELL_TYPES]


# ------------------------------------------------------------------ Gene Lab (systems biology)
def vcell_info() -> dict:
    return vcell.describe()


def vcell_simulate(payload: dict) -> dict:
    """Run the virtual cell. Pure computation: it never touches the world."""
    return vcell.simulate(
        edits=payload.get("edits"),
        env=payload.get("environment"),
        perturbation=str(payload.get("perturbation", "none")),
        dose=float(payload.get("dose", 3.0)),
        duration=float(payload.get("duration", 240.0)),
        at=float(payload.get("at", 40.0)),
    )


def strain_name(edits: dict | None) -> str:
    """A geneticist-style genotype label, e.g. 'ΔsodA fliC↑8 crp(RNAi)'."""
    parts = []
    for gene, e in ((edits or {}).get("genes") or {}).items():
        e = e or {}
        if e.get("knockout"):
            parts.append(f"Δ{gene}")
            continue
        if e.get("promoter") not in (None, 1, 1.0):
            v = float(e["promoter"])
            parts.append(f"{gene}{'↑' if v > 1 else '↓'}{v:g}")
        if e.get("rnai") not in (None, 1, 1.0):
            parts.append(f"{gene}(RNAi)")
        if e.get("sequence") and e["sequence"] != vcell.WT_SEQUENCES.get(gene):
            parts.append(f"{gene}*")
        for reg in e.get("remove_sites") or []:
            parts.append(f"{gene}Δ{reg}-site")
    return " ".join(parts) or "wild type"


def prepare_release(payload: dict) -> dict:
    """Heavy part of a release (runs the virtual cell); safe to call off the simulation thread."""
    edits = payload.get("edits") or {"genes": {}}
    _, notes = vcell.parse_edits(edits)
    eco = vcell.ecology(edits)
    return {"edits": edits, "notes": notes, "ecology": eco, "name": payload.get("name") or strain_name(edits)}


def release_strain(world, payload: dict, prepared: dict | None = None) -> dict:
    """Introduce an engineered strain, plus an unmodified control group, into the dish (a competition assay)."""
    prepared = prepared or prepare_release(payload)
    kind = str(payload.get("archetype", "luca"))
    if kind not in presets.ARCHETYPES:
        raise ValueError(f"unknown archetype '{kind}'")
    count = int(np.clip(int(payload.get("count", 8)), 1, 40))
    x, y = float(payload.get("x", 0.0)), float(payload.get("y", 0.0))
    R = world.cfg.dish_radius - 4
    r = float(np.hypot(x, y))
    if r > R:
        x, y = x * R / r, y * R / r
    mult = [prepared["ecology"]["multipliers"][k] for k in vcell.ECO_KEYS]
    arch = presets.ARCHETYPES[kind]
    sid = world.register_strain(prepared["name"], "engineered", mult, prepared["edits"], prepared["notes"],
                                archetype=kind)
    out = {"strain": sid, "name": prepared["name"], "ecology": prepared["ecology"], "count": count}

    def place(n):
        pos = np.array([[x, y]]) + world.rng.normal(0, 3.0 + n**0.5, (n, 2))
        rr = np.hypot(pos[:, 0], pos[:, 1])
        return pos * np.where(rr > R, R / np.maximum(rr, 1e-9), 1.0)[:, None]

    presets.seed_archetype(world, kind, count, pos=place(count), strain=sid, vmult=mult)
    text = f"Released {count} × {arch.name} [{prepared['name']}]"
    if payload.get("control", True):
        cid = world.register_strain(f"control for {prepared['name']}", "control", [1.0] * 6, None, None,
                                    partner=sid, archetype=kind)
        world.strains[sid]["partner"] = cid
        presets.seed_archetype(world, kind, count, pos=place(count), strain=cid, vmult=[1.0] * 6)
        out["control"] = cid
        text += f" with {count} unmodified controls (competition assay)"
    world.log_event("intervention", text + ".", strain=sid)
    return out


def strains(world) -> list[dict]:
    counts = {}
    if len(world.orgs):
        ids, cnt = np.unique(world.orgs.strain[world.orgs.strain > 0], return_counts=True)
        counts = dict(zip(ids.tolist(), cnt.tolist(), strict=True))
    return [{**s, "count": int(counts.get(sid, 0))} for sid, s in world.strains.items()]
