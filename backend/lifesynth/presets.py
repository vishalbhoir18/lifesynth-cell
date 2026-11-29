"""Ancestral and archetype genomes, and starting communities.

Archetypes are hand-designed founders, a starting point for evolution and not a target.
Each one is a hypothesis about a viable lifestyle: a swimming phototroph colony, a sessile
producer, a grazer, a defended mixotroph and a predator. ``LUCA`` (Last Universal Common
Ancestor) is a single undifferentiated protocyte. The 'primordial' preset seeds only LUCA,
so multicellularity has to evolve from scratch.

Want to propose a new archetype? Add it to ``ARCHETYPES`` and open a pull request (see
CONTRIBUTING.md). It will appear in the frontend's spawn menu automatically.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .brain import BrainBuilder
from .celltypes import FLAGELLOCYTE as FLA
from .celltypes import LIPOCYTE as LIP
from .celltypes import OCULOCYTE as OCU
from .celltypes import PHAGOCYTE as PHA
from .celltypes import PHOTOCYTE as PHO
from .celltypes import PROTOCYTE as PRO
from .celltypes import SPINOCYTE as SPI
from .genome import MAX_CELLS, N_TRAITS, TRAITS, Genomes, encode_trait, layout, mutate

DEFAULT_TRAITS = {
    "size": 1.0,
    "hue": 0.1,
    "diet": 0.25,
    "repro_threshold": 0.65,
    "offspring_investment": 0.45,
    "lifespan": 8000.0,
    "mutation_rate": 0.03,
    "mutation_size": 0.12,
    "clock_freq": 2.0,
    "growth_reserve": 0.15,
}


def _common(b: BrainBuilder) -> BrainBuilder:
    # Mate when well fed; never attack or secrete unless evolution discovers it.
    b.sense("energy", 3, 3.0).hidden_bias(3, -2.0).act(3, "mate", 1.5)
    return b.out_bias("attack", -2.0).out_bias("pheromone", -2.0).out_bias("mate", -0.2)


def luca_brain() -> np.ndarray:
    b = BrainBuilder()
    b.sense("plant_sin", 0, 2.5).act(0, "turn", 2.0)  # chemotaxis towards algae
    b.sense("bias", 1, 0.8).sense("plant_near", 1, -0.7).act(1, "thrust", 1.5)  # explore, slow down to eat
    b.sense("clock", 2, 1.5).act(2, "turn", 0.5)  # rhythmic wandering
    b.sense("org_sin", 4, 2.0).act(4, "turn", -0.6)  # keep some distance from others
    return _common(b).build()


def phototaxis_brain() -> np.ndarray:
    b = BrainBuilder()
    b.sense("light_grad_sin", 0, 3.0).act(0, "turn", 2.0)  # turn towards brighter water
    b.sense("bias", 1, 0.3).sense("light_grad_cos", 1, 1.5).sense("light", 1, -1.0).act(1, "thrust", 1.5)
    b.sense("clock", 2, 1.0).act(2, "turn", 0.3)
    return _common(b).build()


def sessile_brain() -> np.ndarray:
    return _common(BrainBuilder()).build()


def grazer_brain() -> np.ndarray:
    b = BrainBuilder()
    b.sense("plant_sin", 0, 3.0).act(0, "turn", 2.0)
    b.sense("bias", 1, 0.9).sense("plant_near", 1, -0.7).act(1, "thrust", 1.5)
    b.sense("clock", 2, 1.5).act(2, "turn", 0.4)
    # Escape response: a carnivore close by triggers a burst of thrust. The neuron rests near -1,
    # so the output bias cancels its resting contribution.
    b.sense("org_diet", 4, 2.0).sense("org_near", 4, 2.0).hidden_bias(4, -2.5).act(4, "thrust", 0.8)
    b.out_bias("thrust", 0.8)
    b.sense("org_sin", 5, 2.0).act(5, "turn", -0.8)
    return _common(b).build()


def hunter_brain() -> np.ndarray:
    b = BrainBuilder()
    b.sense("org_sin", 0, 3.0).act(0, "turn", 2.2)  # pursue
    b.sense("meat_sin", 1, 2.0).act(1, "turn", 1.0)  # scavenge
    b.sense("bias", 2, 0.6).sense("org_near", 2, 1.2).sense("meat_near", 2, 0.5).act(2, "thrust", 1.4)
    b.sense("clock", 5, 1.5).act(5, "turn", 0.4)
    _common(b)
    # Bite whatever is close and not kin (kin recognition).
    b.sense("org_near", 4, 3.0).sense("org_kin", 4, -3.0).hidden_bias(4, -0.5).act(4, "attack", 2.5)
    b.out_bias("attack", 1.7)  # undo most of the default -2 from _common
    return b.build()


@dataclass(frozen=True)
class Archetype:
    key: str
    name: str
    role: str
    description: str
    traits: dict
    cells: tuple[tuple[int, int, int], ...]  # (parent, hex direction, cell type); the zygote comes first
    brain: Callable[[], np.ndarray]

    def genome(self) -> Genomes:
        g = Genomes.empty(1)
        values = {**DEFAULT_TRAITS, **self.traits}
        g.traits[0] = [encode_trait(t.name, values[t.name]) for t in TRAITS]
        for k, (parent, direction, ctype) in enumerate(self.cells):
            g.bp_parent[0, k] = parent if k else -1
            g.bp_dir[0, k] = direction
            g.bp_type[0, k] = ctype
        g.bp_len[0] = len(self.cells)
        g.brain[0] = self.brain()
        return g

    def describe(self) -> dict:
        g = self.genome()
        hexes = layout(g.bp_type[0], g.bp_parent[0], g.bp_dir[0], int(g.bp_len[0]))
        return {
            "key": self.key,
            "name": self.name,
            "role": self.role,
            "description": self.description,
            "traits": {**DEFAULT_TRAITS, **self.traits},
            "cells": [{"type": int(t), "hex": [int(h[0]), int(h[1])]} for t, h in zip(
                g.bp_type[0, : g.bp_len[0]], hexes, strict=True)],
        }


ARCHETYPES: dict[str, Archetype] = {
    a.key: a
    for a in [
        Archetype(
            "luca", "Protomonas primordialis", "ancestor",
            "A single undifferentiated protocyte, the last universal common ancestor of this world.",
            {}, ((-1, 0, PRO),), luca_brain,
        ),
        Archetype(
            "volvocella", "Chlorosphaera volvocella", "autotroph",
            "A swimming green colony: photocytes around an anterior eyespot, one flagellum, "
            "phototaxis towards bright water. Modelled loosely on Gonium/Pandorina.",
            {"hue": 0.33, "diet": 0.08, "repro_threshold": 0.6, "offspring_investment": 0.35,
             "lifespan": 15000.0, "growth_reserve": 0.1},
            ((-1, 0, PHO), (0, 0, OCU), (0, 1, PHO), (0, 2, PHO), (0, 3, FLA), (0, 4, PHO), (0, 5, PHO)),
            phototaxis_brain,
        ),
        Archetype(
            "chlorococcus", "Chlorococcus sessilis", "autotroph",
            "A sessile producer: three photocytes and a lipid store. It cannot swim and waits for the light.",
            {"size": 1.1, "hue": 0.27, "diet": 0.05, "repro_threshold": 0.6, "offspring_investment": 0.35,
             "lifespan": 14000.0, "growth_reserve": 0.1},
            ((-1, 0, PHO), (0, 0, PHO), (0, 1, PHO), (0, 3, LIP)),
            sessile_brain,
        ),
        Archetype(
            "grazer", "Phagococcus herbivorus", "herbivore",
            "A grazer with a frontal mouth, a trailing flagellum and an eyespot. It flees carnivores.",
            {"size": 0.9, "hue": 0.52, "diet": 0.08, "lifespan": 11000.0, "repro_threshold": 0.55,
             "offspring_investment": 0.35},
            ((-1, 0, LIP), (0, 0, PHA), (0, 3, FLA), (1, 1, OCU)),
            grazer_brain,
        ),
        Archetype(
            "spinoid", "Spinosphaera armata", "omnivore",
            "A defended mixotroph: spines on both flanks, a mouth and a photocyte.",
            {"size": 0.95, "hue": 0.75, "diet": 0.3, "lifespan": 12000.0},
            ((-1, 0, PRO), (0, 0, PHA), (0, 3, FLA), (0, 1, SPI), (0, 5, SPI), (0, 2, PHO)),
            grazer_brain,
        ),
        Archetype(
            "hunter", "Phagosphaera venatrix", "carnivore",
            "A predator: two mouths, two flagella and an eyespot. It pursues and bites non-kin.",
            {"size": 1.05, "hue": 0.97, "diet": 0.88, "repro_threshold": 0.7, "lifespan": 14000.0},
            ((-1, 0, LIP), (0, 0, PHA), (0, 1, PHA), (0, 3, FLA), (0, 4, FLA), (0, 5, OCU)),
            hunter_brain,
        ),
    ]
}

WORLD_PRESETS: dict[str, list[tuple[str, float]]] = {
    "ecosystem": [("luca", 0.36), ("volvocella", 0.15), ("chlorococcus", 0.14), ("grazer", 0.2),
                  ("spinoid", 0.08), ("hunter", 0.07)],
    "primordial": [("luca", 1.0)],
    "predator_prey": [("grazer", 0.6), ("chlorococcus", 0.2), ("hunter", 0.2)],
}


def _split(total: int, mix: list[tuple[str, float]]) -> list[tuple[str, int]]:
    weights = np.array([w for _, w in mix], np.float64)
    raw = total * weights / weights.sum()
    counts = np.floor(raw).astype(int)
    for i in np.argsort(-(raw - counts))[: total - counts.sum()]:
        counts[i] += 1
    return [(k, int(c)) for (k, _), c in zip(mix, counts, strict=True)]


def seed_archetype(world, key: str, n: int, pos: np.ndarray | None = None, species: int | None = None,
                   jitter: float = 0.5, strain: int = 0, vmult=None) -> np.ndarray:
    """Spawn ``n`` developed organisms of an archetype, paying for them from dissolved nutrients."""
    arch = ARCHETYPES[key]
    if n <= 0:
        return np.zeros(0, np.int64)
    base = arch.genome()
    if species is None:
        existing = [s for s in world.species.species.values() if s.name == arch.name and s.parent == -1]
        species = existing[0].id if existing else world.species.create(base, -1, world.tick, name=arch.name)
    g = Genomes.concat([base] * n)
    if jitter > 0:
        g = mutate(world.rng, g, jitter)
        g.bp_type[:], g.bp_parent[:], g.bp_dir[:], g.bp_len[:] = (
            base.bp_type, base.bp_parent, base.bp_dir, base.bp_len)  # keep the designed body plan
    structure, storage = world.body_cost(g, developed=True)
    energy = 0.5 * storage
    need = float((structure + energy).sum())
    available = float(world.env.nutrients.sum())
    if need > 0.9 * available:
        raise ValueError("not enough dissolved nutrients to build these organisms")
    world.env.take_uniform(need)
    if pos is None:
        pos = world.random_positions(n)
    return world.spawn(g, pos, energy, np.full(n, species, np.int32), developed=True, strain=strain, vmult=vmult)


def populate(world, preset: str) -> None:
    cfg = world.cfg
    if preset not in WORLD_PRESETS:
        raise ValueError(f"unknown preset '{preset}' (choose from {', '.join(WORLD_PRESETS)})")
    for key, n in _split(cfg.initial_organisms, WORLD_PRESETS[preset]):
        seed_archetype(world, key, n)
    n_alg = int(cfg.initial_algae)
    if n_alg:
        energy = world.rng.uniform(0.4, 1.4, n_alg)
        taken = world.env.take_uniform(float(energy.sum()))
        energy *= taken / max(float(energy.sum()), 1e-12)
        world.add_food(world.random_positions(n_alg, margin=3.0), energy, 0)


def abiogenesis(world) -> None:
    """Life re-emerges after an extinction: a new LUCA lineage appears."""
    arch = ARCHETYPES["luca"]
    sid = world.species.create(arch.genome(), -1, world.tick, name=f"{arch.name} (re-seeded)")
    try:
        seed_archetype(world, "luca", 24, species=sid, jitter=1.0)
    except ValueError:
        return
    world.log_event("abiogenesis", "Life was re-seeded after a collapse: a new LUCA lineage appears.", species=sid)


def describe() -> dict:
    return {
        "archetypes": [a.describe() for a in ARCHETYPES.values()],
        "presets": {k: [{"key": a, "share": s} for a, s in v] for k, v in WORLD_PRESETS.items()},
        "max_cells": MAX_CELLS,
        "n_traits": N_TRAITS,
    }
