"""Heredity: genomes, mutation, recombination and genetic distance.

A genome has three chromosomes:

* **traits**: physiological and life-history genes, stored normalised to [0, 1]
  and decoded through ``TRAITS`` (some on a log scale);
* **body plan**: a developmental program of up to ``MAX_CELLS`` cell genes.
  Gene *k* says: "divide from cell ``parent[k]`` in hex direction ``dir[k]``, and
  differentiate into ``type[k]``". The daughter cell stays attached. This is clonal
  multicellularity by persistent adhesion of daughter cells, the route snowflake yeast
  takes in the lab (Ratcliff et al. 2012, 2015);
* **brain**: synaptic weights of the recurrent neural network (see ``brain.py``).

Mutation rate and mutation size are themselves genes, so evolvability can evolve.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np

from .brain import N_HID, N_IN, N_OUT, SEGMENTS, W_SIZE
from .celltypes import N_TYPES

MAX_CELLS = 12

# Axial hex directions in counter-clockwise order; direction k points at 60*k degrees.
HEX_DIRS = np.array([(1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1)], dtype=np.int16)


@dataclass(frozen=True)
class Trait:
    name: str
    lo: float
    hi: float
    scale: str  # "linear" | "log"
    desc: str


TRAITS: list[Trait] = [
    Trait("size", 0.7, 1.5, "linear", "Cell radius; bigger cells cost more but store more"),
    Trait("hue", 0.0, 1.0, "linear", "Pigment hue, a heritable neutral marker of ancestry"),
    Trait("diet", 0.0, 1.0, "linear", "Digestive specialisation: 0 herbivore, 1 carnivore"),
    Trait("repro_threshold", 0.45, 0.95, "linear", "Energy fraction needed before dividing"),
    Trait("offspring_investment", 0.15, 0.6, "linear", "Share of energy given to each offspring (r/K)"),
    Trait("lifespan", 4000.0, 40000.0, "log", "Genetic lifespan in ticks (Gompertz ageing)"),
    Trait("mutation_rate", 0.005, 0.15, "log", "Per-gene mutation probability"),
    Trait("mutation_size", 0.03, 0.5, "log", "Size of mutational steps"),
    Trait("clock_freq", 0.5, 8.0, "log", "Internal oscillator, cycles per day"),
    Trait("growth_reserve", 0.05, 0.7, "linear", "Energy reserve kept before building a new cell"),
]
N_TRAITS = len(TRAITS)
T = {t.name: i for i, t in enumerate(TRAITS)}


def decode_traits(norm: np.ndarray) -> dict[str, np.ndarray]:
    """Map normalised genes (n, N_TRAITS) to physical values."""
    out: dict[str, np.ndarray] = {}
    g = np.clip(norm.astype(np.float64), 0.0, 1.0)
    for i, t in enumerate(TRAITS):
        col = g[:, i]
        if t.scale == "log":
            out[t.name] = t.lo * (t.hi / t.lo) ** col
        else:
            out[t.name] = t.lo + (t.hi - t.lo) * col
    return out


def encode_trait(name: str, value: float) -> float:
    t = TRAITS[T[name]]
    if t.scale == "log":
        return float(np.clip(np.log(value / t.lo) / np.log(t.hi / t.lo), 0, 1))
    return float(np.clip((value - t.lo) / (t.hi - t.lo), 0, 1))


@dataclass
class Genomes:
    """A batch of genomes stored as a struct of arrays (row i = genome i)."""

    traits: np.ndarray  # (n, N_TRAITS) float32 in [0, 1]
    brain: np.ndarray  # (n, W_SIZE) float32
    bp_type: np.ndarray  # (n, MAX_CELLS) int8
    bp_parent: np.ndarray  # (n, MAX_CELLS) int8, -1 for the zygote
    bp_dir: np.ndarray  # (n, MAX_CELLS) int8 in 0..5
    bp_len: np.ndarray  # (n,) int8 in 1..MAX_CELLS

    def __len__(self) -> int:
        return int(self.traits.shape[0])

    @classmethod
    def empty(cls, n: int = 0) -> Genomes:
        parent = np.zeros((n, MAX_CELLS), np.int8)
        parent[:, 0] = -1
        return cls(
            traits=np.full((n, N_TRAITS), 0.5, np.float32),
            brain=np.zeros((n, W_SIZE), np.float32),
            bp_type=np.zeros((n, MAX_CELLS), np.int8),
            bp_parent=parent,
            bp_dir=np.zeros((n, MAX_CELLS), np.int8),
            bp_len=np.ones(n, np.int8),
        )

    def copy(self) -> Genomes:
        return Genomes(**{f.name: getattr(self, f.name).copy() for f in fields(self)})

    def take(self, idx) -> Genomes:
        return Genomes(**{f.name: getattr(self, f.name)[idx].copy() for f in fields(self)})

    @classmethod
    def concat(cls, parts: list[Genomes]) -> Genomes:
        if not parts:
            return cls.empty(0)
        return cls(**{f.name: np.concatenate([getattr(p, f.name) for p in parts]) for f in fields(cls)})

    def as_dict(self) -> dict[str, np.ndarray]:
        return {f.name: getattr(self, f.name) for f in fields(self)}


# --------------------------------------------------------------------------- development
def hex_to_xy(hexes: np.ndarray, spacing: float = 1.0) -> np.ndarray:
    q = hexes[..., 0].astype(np.float64)
    r = hexes[..., 1].astype(np.float64)
    return np.stack([spacing * (q + 0.5 * r), spacing * (r * np.sqrt(3.0) / 2.0)], axis=-1)


def place_cell(existing: np.ndarray, parent_hex: np.ndarray, direction: int) -> np.ndarray:
    """Choose the hex for a new daughter cell.

    The daughter goes in the gene's direction. If that spot is taken it rotates to the
    next free neighbour; this is developmental plasticity. If the parent is fully
    surrounded, the free hex nearest the parent is used.
    """
    occupied = {(int(a), int(b)) for a, b in existing}
    for rot in range(6):
        cand = parent_hex + HEX_DIRS[(direction + rot) % 6]
        if (int(cand[0]), int(cand[1])) not in occupied:
            return cand.astype(np.int16)
    # Parent is enclosed: breadth-first search for the nearest free hex.
    frontier = [tuple(int(v) for v in parent_hex)]
    seen = set(frontier)
    while frontier:
        nxt = []
        for h in frontier:
            for d in range(6):
                c = (h[0] + int(HEX_DIRS[(direction + d) % 6][0]), h[1] + int(HEX_DIRS[(direction + d) % 6][1]))
                if c in seen:
                    continue
                if c not in occupied:
                    return np.array(c, np.int16)
                seen.add(c)
                nxt.append(c)
        frontier = nxt
    raise RuntimeError("no free hex found")  # unreachable for finite bodies


def layout(bp_type: np.ndarray, bp_parent: np.ndarray, bp_dir: np.ndarray, n: int) -> np.ndarray:
    """Full developmental layout (n, 2) of hex coordinates for one body plan."""
    hexes = np.zeros((n, 2), np.int16)
    for k in range(1, n):
        p = int(np.clip(bp_parent[k], 0, k - 1))
        hexes[k] = place_cell(hexes[:k], hexes[p], int(bp_dir[k]) % 6)
    return hexes


# --------------------------------------------------------------------------- variation
def _reflect01(x: np.ndarray) -> np.ndarray:
    x = np.abs(x)
    return 1.0 - np.abs(1.0 - np.mod(x, 2.0))


def mutate(rng: np.random.Generator, g: Genomes, scale: float = 1.0) -> Genomes:
    """Return mutated copies of ``g``. Every lineage's own mutation genes set its rates."""
    g = g.copy()
    n = len(g)
    if n == 0 or scale <= 0:
        return g
    tr = decode_traits(g.traits)
    rate = np.clip(tr["mutation_rate"] * scale, 0.0, 0.5)[:, None]
    size = tr["mutation_size"][:, None]

    # Point mutations in trait genes (normalised space, reflected at the bounds).
    hit = rng.random(g.traits.shape) < rate * 1.5
    g.traits = _reflect01(g.traits + hit * rng.normal(0.0, 1.0, g.traits.shape) * size * 0.35).astype(np.float32)

    # Synaptic mutations: weight drift, occasional deletion (a synapse is lost).
    hit = rng.random(g.brain.shape) < rate
    g.brain = g.brain + (hit * rng.normal(0.0, 1.0, g.brain.shape) * size).astype(np.float32)
    lost = rng.random(g.brain.shape) < rate * 0.04
    g.brain[lost] = 0.0
    np.clip(g.brain, -4.0, 4.0, out=g.brain)

    # Body-plan mutations: change fate, direction or parent; duplicate or delete a cell gene.
    p_bp = np.clip(rate[:, 0] * 4.0, 0.0, 0.6)
    for i in np.nonzero(rng.random(n) < p_bp)[0]:
        _mutate_body_plan(rng, g, int(i))
    return g


def _mutate_body_plan(rng: np.random.Generator, g: Genomes, i: int) -> None:
    length = int(g.bp_len[i])
    op = rng.choice(5, p=[0.36, 0.18, 0.1, 0.26, 0.1])
    if op == 0:  # cell fate (differentiation) change
        k = rng.integers(length)
        g.bp_type[i, k] = rng.integers(N_TYPES)
    elif op == 1 and length > 1:  # direction of division
        k = rng.integers(1, length)
        g.bp_dir[i, k] = (int(g.bp_dir[i, k]) + rng.choice([-1, 1])) % 6
    elif op == 2 and length > 1:  # which cell divides
        k = rng.integers(1, length)
        g.bp_parent[i, k] = rng.integers(0, k)
    elif op == 3 and length < MAX_CELLS:  # gene duplication: one more cell
        src = rng.integers(length)
        g.bp_type[i, length] = g.bp_type[i, src]
        g.bp_parent[i, length] = rng.integers(0, length)
        g.bp_dir[i, length] = rng.integers(6)
        g.bp_len[i] = length + 1
    elif op == 4 and length > 1:  # deletion of the last cell gene
        g.bp_len[i] = length - 1


def recombine(rng: np.random.Generator, a: Genomes, b: Genomes) -> Genomes:
    """Sexual recombination of paired rows of ``a`` and ``b``.

    Traits: uniform crossover. Brain: whole hidden neurons (inputs, bias, outputs)
    are inherited as functional units. Body plan: inherited intact from one parent,
    because developmental programs only work as a set.
    """
    n = len(a)
    child = a.copy()
    pick = rng.random(a.traits.shape) < 0.5
    child.traits = np.where(pick, a.traits, b.traits)

    neuron_from_b = rng.random((n, N_HID)) < 0.5
    mask = np.zeros((n, W_SIZE), bool)
    o, s = SEGMENTS["w_ih"]
    mask[:, o : o + s] = np.repeat(neuron_from_b, N_IN, axis=1)
    o, s = SEGMENTS["w_hh"]
    mask[:, o : o + s] = np.repeat(neuron_from_b, N_HID, axis=1)
    o, s = SEGMENTS["b_h"]
    mask[:, o : o + s] = neuron_from_b
    o, s = SEGMENTS["w_ho"]
    mask[:, o : o + s] = np.tile(neuron_from_b, (1, N_OUT))
    o, s = SEGMENTS["b_o"]
    mask[:, o : o + s] = rng.random((n, N_OUT)) < 0.5
    child.brain = np.where(mask, b.brain, a.brain).astype(np.float32)

    plan_from_b = rng.random(n) < 0.5
    for name in ("bp_type", "bp_parent", "bp_dir"):
        arr = getattr(child, name)
        arr[plan_from_b] = getattr(b, name)[plan_from_b]
    child.bp_len[plan_from_b] = b.bp_len[plan_from_b]
    return child


# --------------------------------------------------------------------------- distance
def trait_distance(ta: np.ndarray, tb: np.ndarray) -> np.ndarray:
    return np.abs(ta.astype(np.float64) - tb.astype(np.float64)).mean(axis=-1)


def body_plan_distance(a: Genomes, b: Genomes) -> np.ndarray:
    k = np.arange(MAX_CELLS)[None, :]
    in_a = k < a.bp_len[:, None]
    in_b = k < b.bp_len[:, None]
    both = in_a & in_b
    diff = (in_a != in_b).astype(np.float64)
    diff += both * (a.bp_type != b.bp_type)
    diff += both * 0.5 * (a.bp_dir != b.bp_dir) * (k > 0)
    # Normalise by body size: changing the only cell of a unicell is a bigger step than
    # changing one cell of a twelve-celled colony.
    scale = np.maximum(a.bp_len, b.bp_len).astype(np.float64) + 2.0
    return np.clip(diff.sum(axis=1) / scale, 0, 1)


def genetic_distance(a: Genomes, b: Genomes) -> np.ndarray:
    """Distance between paired rows: weighted traits + body plan + brain."""
    dt = trait_distance(a.traits, b.traits)
    db = body_plan_distance(a, b)
    dn = np.clip(np.abs(a.brain.astype(np.float64) - b.brain).mean(axis=1) / 0.5, 0, 1)
    return 0.5 * dt + 0.3 * db + 0.2 * dn


def describe() -> dict:
    return {
        "traits": [{"name": t.name, "lo": t.lo, "hi": t.hi, "scale": t.scale, "desc": t.desc} for t in TRAITS],
        "max_cells": MAX_CELLS,
        "outputs": N_OUT,
    }
