"""Species, binomial names and the phylogenetic tree.

A newborn joins its parent's species unless its genome has drifted further than
``speciation_threshold`` from that species' founder genome. Then it founds a new
species and the parent species becomes its ancestor. This is a genetic-cluster
species concept; reproductive isolation also arises separately through
``mate_compatibility``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .celltypes import CELL_TYPES
from .genome import Genomes, decode_traits, genetic_distance

_GENUS_ROOT = ["Proto", "Chloro", "Flagello", "Phago", "Oculo", "Spino", "Lipo"]
_SYLLABLES = ["ra", "li", "ve", "no", "ta", "ri", "sa", "mi", "lo", "ka", "de", "phy", "xi", "zo", "an", "el",
              "or", "um", "is", "cy", "the", "mo", "pa", "vi", "lu", "ne", "si", "ga"]
_ENDINGS = ["us", "a", "is", "um", "ensis", "oides", "ii", "ata"]


def _genus_suffix(cells: int) -> str:
    if cells <= 1:
        return "monas"
    if cells == 2:
        return "diplon"
    if cells <= 4:
        return "coccus"
    if cells <= 7:
        return "sphaera"
    return "volvox"


def binomial_name(species_id: int, bp_type: np.ndarray, bp_len: int) -> str:
    rng = np.random.default_rng(species_id * 7919 + 17)
    types = bp_type[:bp_len]
    dominant = int(np.bincount(types, minlength=len(CELL_TYPES)).argmax())
    genus = _GENUS_ROOT[dominant] + _genus_suffix(bp_len)
    n_syl = int(rng.integers(2, 4))
    epithet = "".join(rng.choice(_SYLLABLES, n_syl)) + str(rng.choice(_ENDINGS))
    return f"{genus} {epithet}"


@dataclass
class Species:
    id: int
    parent: int  # -1 for a root lineage
    born: int
    name: str
    hue: float
    diet: float
    cells: int
    founder: Genomes
    extinct: int | None = None
    count: int = 0
    peak: int = 0
    total: int = 0
    meta: dict = field(default_factory=dict)

    def summary(self) -> dict:
        return {
            "id": self.id,
            "parent": self.parent,
            "born": self.born,
            "extinct": self.extinct,
            "name": self.name,
            "hue": round(float(self.hue), 4),
            "diet": round(float(self.diet), 3),
            "cells": int(self.cells),
            "count": int(self.count),
            "peak": int(self.peak),
            "total": int(self.total),
        }


class SpeciesRegistry:
    def __init__(self, threshold: float) -> None:
        self.threshold = threshold
        self.species: dict[int, Species] = {}
        self.next_id = 1
        self.events: list[tuple[int, str, dict]] = []  # (tick, kind, data), drained by the world

    def create(self, genome: Genomes, parent: int, tick: int, name: str | None = None) -> int:
        sid = self.next_id
        self.next_id += 1
        tr = decode_traits(genome.traits)
        bp_len = int(genome.bp_len[0])
        self.species[sid] = Species(
            id=sid,
            parent=parent,
            born=tick,
            name=name or binomial_name(sid, genome.bp_type[0], bp_len),
            hue=float(tr["hue"][0]),
            diet=float(tr["diet"][0]),
            cells=bp_len,
            founder=genome.take([0]),
        )
        if parent > 0:
            self.events.append((tick, "speciation", {"species": sid, "parent": parent,
                                                     "name": self.species[sid].name}))
        return sid

    def assign(self, children: Genomes, parent_species: np.ndarray, tick: int) -> np.ndarray:
        """Species id for each child; founds new species where the genome has drifted too far."""
        out = parent_species.astype(np.int32).copy()
        if len(children) == 0:
            return out
        founders = Genomes.concat([self.species[int(s)].founder for s in parent_species])
        dist = genetic_distance(children, founders)
        for i in np.nonzero(dist > self.threshold)[0]:
            out[i] = self.create(children.take([int(i)]), int(parent_species[i]), tick)
        for s in out:
            self.species[int(s)].total += 1
        return out

    def update_counts(self, species_ids: np.ndarray, tick: int) -> None:
        counts: dict[int, int] = {}
        if len(species_ids):
            ids, cnt = np.unique(species_ids, return_counts=True)
            counts = dict(zip(ids.tolist(), cnt.tolist(), strict=True))
        for sid, sp in self.species.items():
            c = counts.get(sid, 0)
            sp.count = c
            sp.peak = max(sp.peak, c)
            if c == 0 and sp.extinct is None:
                sp.extinct = tick
                if sp.peak >= 3:
                    self.events.append((tick, "extinction", {"species": sid, "name": sp.name, "peak": sp.peak}))
            elif c > 0 and sp.extinct is not None:
                sp.extinct = None  # revived (e.g. a snapshot was loaded)

    def alive(self) -> list[Species]:
        return [s for s in self.species.values() if s.count > 0]

    def tree(self, min_peak: int = 3, limit: int = 400) -> list[dict]:
        """Phylogeny for display. Tiny extinct twigs are pruned; ancestors of shown nodes are always kept."""
        keep = {sid for sid, s in self.species.items() if s.count > 0 or s.peak >= min_peak}
        for sid in list(keep):
            p = self.species[sid].parent
            while p > 0 and p not in keep:
                keep.add(p)
                p = self.species[p].parent
        nodes = sorted((self.species[s] for s in keep), key=lambda s: (-(s.count > 0), -s.peak))[:limit]
        shown = {s.id for s in nodes}
        out = []
        for s in nodes:
            d = s.summary()
            p = s.parent
            while p > 0 and p not in shown:
                p = self.species[p].parent
            d["parent"] = p
            out.append(d)
        return sorted(out, key=lambda d: d["born"])

    # ------------------------------------------------------------------ persistence
    def state(self) -> tuple[dict, dict[str, np.ndarray]]:
        meta = {"threshold": self.threshold, "next_id": self.next_id, "species": []}
        arrays: dict[str, np.ndarray] = {}
        for sid, s in self.species.items():
            meta["species"].append({**s.summary(), "meta": s.meta})
            for k, v in s.founder.as_dict().items():
                arrays[f"sp{sid}_{k}"] = v
        return meta, arrays

    @classmethod
    def from_state(cls, meta: dict, arrays: dict[str, np.ndarray]) -> SpeciesRegistry:
        reg = cls(float(meta["threshold"]))
        reg.next_id = int(meta["next_id"])
        for d in meta["species"]:
            sid = int(d["id"])
            founder = Genomes(**{k: arrays[f"sp{sid}_{k}"] for k in Genomes.empty(0).as_dict()})
            reg.species[sid] = Species(
                id=sid, parent=int(d["parent"]), born=int(d["born"]), name=d["name"], hue=float(d["hue"]),
                diet=float(d["diet"]), cells=int(d["cells"]), founder=founder, extinct=d["extinct"],
                count=int(d["count"]), peak=int(d["peak"]), total=int(d["total"]), meta=d.get("meta", {}),
            )
        return reg
