"""The world: one tick of life in a closed digital petri dish.

Each tick runs, in order:

1. **sense**: chemoreception, eyespots, kin recognition, internal state
2. **think**: every recurrent neural network updates in one batch
3. **act**: flagellar thrust and torque in a viscous, low-Reynolds-number fluid,
   plus Brownian jitter
4. **collide**: cells of different organisms push apart, and contacts are recorded
5. **metabolise**: photosynthesis (light + Michaelis-Menten nutrient uptake), feeding,
   predation, Kleiber-scaled respiration with Q10 temperature dependence
6. **live and die**: homeostasis (health), Gompertz-Makeham ageing, starvation
7. **develop and reproduce**: cell division along the body-plan genes; asexual
   fission or sexual recombination; mutation; speciation
8. **ecology**: algae logistic growth and seeding, decomposition, diffusion

Matter is conserved. Dissolved nutrients, algae, detritus and living biomass
always add up to ``expected_biomass``, and ``tests/test_world.py`` checks it.
Light is the only energy that enters the dish. Matter cycles; energy flows through.
"""

from __future__ import annotations

import json
from collections import deque
from types import SimpleNamespace
from typing import Any

import numpy as np
from scipy.spatial import cKDTree

from . import brain as B
from .celltypes import DEFENSE, FEED, LIPOCYTE, MOTOR, N_TYPES, PHOTO, SENSE, SPINOCYTE, STORAGE, UPKEEP
from .config import WorldConfig
from .environment import Environment
from .genome import (
    MAX_CELLS,
    N_TRAITS,
    TRAITS,
    Genomes,
    T,
    decode_traits,
    hex_to_xy,
    layout,
    mutate,
    place_cell,
    recombine,
    trait_distance,
)
from .species import SpeciesRegistry

C = MAX_CELLS
CELL_SPACING = 1.84  # distance between bonded cell centres, in cell radii
SENSE_BASE = 9.0  # chemosensory range without eyespots
SENSE_PER_EYE = 16.0
SENSE_MAX = 90.0
ALGAE, MEAT = 0, 1
SNAPSHOT_VERSION = 1
SNAPSHOT_FORMATS = ("lifesynth-snapshot", "cybercell-snapshot")  # the second: files saved before the rename

ORG_FIELDS: dict[str, tuple[tuple[int, ...], Any]] = {
    "id": ((), np.int64),
    "pos": ((2,), np.float64),
    "vel": ((2,), np.float64),
    "angle": ((), np.float64),
    "angvel": ((), np.float64),
    "energy": ((), np.float64),
    "health": ((), np.float64),
    "age": ((), np.int64),
    "generation": ((), np.int32),
    "species": ((), np.int32),
    "parent": ((), np.int64),
    "born": ((), np.int64),
    "children": ((), np.int32),
    "n_cells": ((), np.int16),
    "cell_type": ((C,), np.int8),
    "cell_hex": ((C, 2), np.int16),
    "cell_local": ((C, 2), np.float64),
    "cell_dir": ((C,), np.float64),
    "dev_timer": ((), np.int32),
    "repro_timer": ((), np.int32),
    "pain": ((), np.float32),
    "attacker": ((), np.int64),
    "hidden": ((B.N_HID,), np.float32),
    "inputs": ((B.N_IN,), np.float32),
    "outputs": ((B.N_OUT,), np.float32),
    "traits": ((N_TRAITS,), np.float32),
    "brain": ((B.W_SIZE,), np.float32),
    "bp_type": ((C,), np.int8),
    "bp_parent": ((C,), np.int8),
    "bp_dir": ((C,), np.int8),
    "bp_len": ((), np.int8),
    "eaten_plant": ((), np.float32),
    "eaten_meat": ((), np.float32),
    "photosynth": ((), np.float32),
    "kills": ((), np.int32),
    # Engineered strains (Gene Lab): strain id (0 = natural) and the molecular-phenotype multipliers
    # computed by the virtual cell, in the order of vcell.ECO_KEYS.
    "strain": ((), np.int32),
    "vmult": ((6,), np.float32),
}
VM_PHOTO, VM_DIGEST, VM_MOTOR, VM_STORE, VM_GROWTH, VM_STRESS = range(6)
FOOD_FIELDS: dict[str, tuple[tuple[int, ...], Any]] = {
    "pos": ((2,), np.float64),
    "energy": ((), np.float64),
    "kind": ((), np.int8),
    "age": ((), np.int32),
}


class Table:
    """A struct of arrays with cheap append and filter."""

    FIELDS: dict[str, tuple[tuple[int, ...], Any]] = {}
    DEFAULTS: dict[str, float] = {}  # fill value for columns not given to append()
    OPTIONAL: frozenset[str] = frozenset()  # columns that older snapshots may lack

    def __init__(self) -> None:
        for name, (shape, dtype) in self.FIELDS.items():
            setattr(self, name, np.zeros((0, *shape), dtype))

    def __len__(self) -> int:
        return int(getattr(self, next(iter(self.FIELDS))).shape[0])

    def append(self, **cols: Any) -> None:
        n = len(next(iter(cols.values())))
        if n == 0:
            return
        for name, (shape, dtype) in self.FIELDS.items():
            cur = getattr(self, name)
            if name in cols and cols[name] is not None:
                new = np.asarray(cols[name], dtype).reshape((n, *shape))
            else:
                new = np.full((n, *shape), self.DEFAULTS.get(name, 0), dtype)
            setattr(self, name, np.concatenate([cur, new]))

    def keep(self, mask: np.ndarray) -> None:
        for name in self.FIELDS:
            setattr(self, name, getattr(self, name)[mask])

    def state(self, prefix: str) -> dict[str, np.ndarray]:
        return {prefix + name: getattr(self, name) for name in self.FIELDS}

    def load(self, arrays: dict[str, np.ndarray], prefix: str) -> None:
        n = None
        present = [name for name in self.FIELDS if prefix + name in arrays]
        rows = np.asarray(arrays[prefix + present[0]]).shape[0] if present else 0
        for name, (shape, dtype) in self.FIELDS.items():
            if prefix + name not in arrays:
                if name not in self.OPTIONAL:
                    raise ValueError(f"snapshot is missing field {prefix}{name}")
                setattr(self, name, np.full((rows, *shape), self.DEFAULTS.get(name, 0), dtype))
                continue
            arr = np.asarray(arrays[prefix + name])
            if arr.shape[1:] != shape:
                raise ValueError(f"snapshot field {prefix}{name} has shape {arr.shape}, expected (*, {shape})")
            if n is None:
                n = arr.shape[0]
            elif arr.shape[0] != n:
                raise ValueError(f"snapshot field {prefix}{name} has inconsistent length")
            setattr(self, name, arr.astype(dtype, copy=True))


class Population(Table):
    FIELDS = ORG_FIELDS
    DEFAULTS = {"vmult": 1.0}
    OPTIONAL = frozenset({"strain", "vmult"})

    def genomes(self, idx=slice(None)) -> Genomes:
        return Genomes(
            traits=self.traits[idx].copy(),
            brain=self.brain[idx].copy(),
            bp_type=self.bp_type[idx].copy(),
            bp_parent=self.bp_parent[idx].copy(),
            bp_dir=self.bp_dir[idx].copy(),
            bp_len=self.bp_len[idx].copy(),
        )

    def index_of(self, org_id: int) -> int | None:
        hit = np.nonzero(self.id == org_id)[0]
        return int(hit[0]) if len(hit) else None


class Food(Table):
    FIELDS = FOOD_FIELDS


def food_radius(energy: np.ndarray) -> np.ndarray:
    return 0.3 + 0.32 * np.sqrt(np.maximum(energy, 0.0))


def _scatter(n: int, idx: np.ndarray, values: np.ndarray) -> np.ndarray:
    return np.bincount(idx, weights=values, minlength=n) if len(idx) else np.zeros(n)


def _scatter2(n: int, idx: np.ndarray, vec: np.ndarray) -> np.ndarray:
    out = np.zeros((n, 2))
    if len(idx):
        out[:, 0] = np.bincount(idx, weights=vec[:, 0], minlength=n)
        out[:, 1] = np.bincount(idx, weights=vec[:, 1], minlength=n)
    return out


def local_geometry(hexes: np.ndarray, types: np.ndarray, size: float) -> tuple[np.ndarray, np.ndarray]:
    """Cell centres relative to the body's centre of mass, plus each cell's facing angle."""
    xy = hex_to_xy(hexes, CELL_SPACING * size)
    xy = xy - xy.mean(axis=0)
    radial = np.arctan2(xy[:, 1], xy[:, 0])
    centred = np.hypot(xy[:, 0], xy[:, 1]) < 0.3 * size
    dirs = np.where(centred, 0.0, radial)
    # Eyespots and mouths look forward-outward; flagella align with the heading so they trail behind.
    fwd = np.arctan2(np.sin(radial), np.cos(radial) + 1.0)
    dirs = np.where(np.isin(types, (3, 4)) & ~centred, fwd, dirs)
    dirs = np.where(types == 2, 0.0, dirs)
    return xy, dirs


class World:
    def __init__(self, config: WorldConfig | None = None, seed_life: bool = True) -> None:
        self.cfg = cfg = config or WorldConfig()
        self.rng = np.random.default_rng(cfg.seed)
        self.tick = 0
        self.env = Environment(cfg, self.rng)
        self.orgs = Population()
        self.food = Food()
        self.species = SpeciesRegistry(cfg.speciation_threshold)
        self.next_org_id = 1
        self.expected_biomass = float(cfg.total_biomass)
        self.history: deque[dict] = deque(maxlen=4000)
        self.events: deque[dict] = deque(maxlen=400)
        self.event_seq = 0
        self.counters = dict.fromkeys(("births", "deaths", "kills", "matings", "starved", "aged", "killed"), 0)
        self.totals = dict(self.counters)
        self.records = {"max_cells": 1, "max_generation": 0, "max_species": 0, "first_kill": None}
        self.strains: dict[int, dict] = {}  # Gene Lab strains released into the dish
        self.next_strain_id = 1
        self.env.add_uniform(self.expected_biomass)
        self.env.update_light(0)
        if seed_life:
            from .presets import populate

            populate(self, cfg.preset)
            self.records["max_cells"] = int(self.orgs.n_cells.max()) if len(self.orgs) else 1
            self._record_stats()

    # ================================================================== public helpers
    def genome_of(self, idx) -> Genomes:
        return self.orgs.genomes(idx)

    def total_biomass(self) -> float:
        O = self.orgs
        size = decode_traits(O.traits)["size"] if len(O) else np.zeros(0)
        structure = float((O.n_cells * size**2).sum() * self.cfg.cell_biomass)
        return float(self.env.nutrients.sum() + self.food.energy.sum() + O.energy.sum() + structure)

    def log_event(self, kind: str, text: str, **data: Any) -> None:
        self.event_seq += 1
        self.events.append({"seq": self.event_seq, "tick": self.tick, "kind": kind, "text": text, "data": data})

    def spawn(
        self,
        genomes: Genomes,
        pos: np.ndarray,
        energy: np.ndarray,
        species: np.ndarray,
        parents: np.ndarray | None = None,
        generation: np.ndarray | None = None,
        developed: bool = False,
        angle: np.ndarray | None = None,
        strain: np.ndarray | int | None = None,
        vmult: np.ndarray | None = None,
    ) -> np.ndarray:
        """Add organisms. The caller is responsible for the biomass they are made of."""
        n = len(genomes)
        if n == 0:
            return np.zeros(0, np.int64)
        size = decode_traits(genomes.traits)["size"]
        cell_type = np.full((n, C), -1, np.int8)
        cell_hex = np.zeros((n, C, 2), np.int16)
        cell_local = np.zeros((n, C, 2), np.float64)
        cell_dir = np.zeros((n, C), np.float64)
        n_cells = np.ones(n, np.int16)
        for i in range(n):
            k = int(genomes.bp_len[i]) if developed else 1
            hexes = layout(genomes.bp_type[i], genomes.bp_parent[i], genomes.bp_dir[i], k)
            types = genomes.bp_type[i, :k]
            local, dirs = local_geometry(hexes, types, float(size[i]))
            cell_type[i, :k] = types
            cell_hex[i, :k] = hexes
            cell_local[i, :k] = local
            cell_dir[i, :k] = dirs
            n_cells[i] = k
        ids = np.arange(self.next_org_id, self.next_org_id + n, dtype=np.int64)
        self.next_org_id += n
        self.orgs.append(
            id=ids,
            pos=pos,
            vel=np.zeros((n, 2)),
            angle=angle if angle is not None else self.rng.uniform(-np.pi, np.pi, n),
            energy=energy,
            health=np.ones(n),
            age=np.zeros(n),
            generation=generation if generation is not None else np.zeros(n),
            species=species,
            parent=parents if parents is not None else np.full(n, -1),
            born=np.full(n, self.tick),
            n_cells=n_cells,
            cell_type=cell_type,
            cell_hex=cell_hex,
            cell_local=cell_local,
            cell_dir=cell_dir,
            dev_timer=np.full(n, self.cfg.growth_interval // 2),
            repro_timer=np.full(n, self.cfg.min_repro_age),
            attacker=np.full(n, -1),
            traits=genomes.traits,
            brain=genomes.brain,
            bp_type=genomes.bp_type,
            bp_parent=genomes.bp_parent,
            bp_dir=genomes.bp_dir,
            bp_len=genomes.bp_len,
            strain=None if strain is None else np.broadcast_to(np.asarray(strain, np.int32), (n,)),
            vmult=None if vmult is None else np.broadcast_to(np.asarray(vmult, np.float32), (n, 6)),
        )
        return ids

    def register_strain(self, name: str, kind: str, vmult, edits: dict | None = None, notes=None,
                        partner: int | None = None, archetype: str = "") -> int:
        """Record a Gene Lab strain so its descendants can be tracked in the dish."""
        sid = self.next_strain_id
        self.next_strain_id += 1
        self.strains[sid] = {
            "id": sid, "name": name, "kind": kind, "born": self.tick, "archetype": archetype,
            "vmult": [round(float(v), 4) for v in np.asarray(vmult, np.float64)],
            "edits": edits or {"genes": {}}, "notes": notes or [], "partner": partner,
        }
        return sid

    def body_cost(self, genomes: Genomes, developed: bool) -> tuple[np.ndarray, np.ndarray]:
        """(structural biomass, storage capacity) of new bodies built from ``genomes``."""
        area = decode_traits(genomes.traits)["size"] ** 2
        cells = genomes.bp_len.astype(np.float64) if developed else np.ones(len(genomes))
        lipo = np.zeros(len(genomes))
        if developed:
            k = np.arange(C)[None, :] < genomes.bp_len[:, None]
            lipo = ((genomes.bp_type == LIPOCYTE) & k).sum(axis=1)
        structure = cells * area * self.cfg.cell_biomass
        storage = (self.cfg.cell_storage * cells + self.cfg.lipocyte_storage * lipo) * area
        return structure, storage

    def random_positions(self, n: int, margin: float = 6.0) -> np.ndarray:
        r = (self.cfg.dish_radius - margin) * np.sqrt(self.rng.random(n))
        a = self.rng.uniform(0, 2 * np.pi, n)
        return np.stack([r * np.cos(a), r * np.sin(a)], axis=1)

    def add_food(self, pos: np.ndarray, energy: np.ndarray, kind: int) -> None:
        """Add food particles; anything beyond the food cap dissolves straight into nutrients."""
        n = len(pos)
        if n == 0:
            return
        room = max(0, self.cfg.max_food - len(self.food))
        if room < n:
            spill = np.arange(room, n)
            gi = self.env.nearest_inside(self.env.index(pos[spill]))
            self.env.add(self.env.nutrients, gi, energy[spill])
            pos, energy = pos[:room], energy[:room]
        self.food.append(pos=pos, energy=energy, kind=np.full(len(pos), kind), age=np.zeros(len(pos)))

    def cell_positions(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(organism index, cell slot, world xy, cell type) for every living cell."""
        O = self.orgs
        oi, ci = np.nonzero(O.cell_type >= 0)
        c, s = np.cos(O.angle), np.sin(O.angle)
        lx = O.cell_local[oi, ci, 0]
        ly = O.cell_local[oi, ci, 1]
        cx = O.pos[oi, 0] + c[oi] * lx - s[oi] * ly
        cy = O.pos[oi, 1] + s[oi] * lx + c[oi] * ly
        return oi, ci, np.stack([cx, cy], axis=1), O.cell_type[oi, ci]

    # ================================================================== the tick
    def step(self, n: int = 1) -> None:
        for _ in range(n):
            self._step()

    def _step(self) -> None:
        cfg, env = self.cfg, self.env
        self.tick += 1
        if self.tick % 4 == 0:
            env.update_light(self.tick)
        self.species.threshold = cfg.speciation_threshold

        if len(self.orgs):
            ctx = self._derive()
            org_gi = env.nearest_inside(env.index(self.orgs.pos))
            x = self._sense(ctx, org_gi)
            h, out = B.forward(self.orgs.brain, x, self.orgs.hidden)
            O = self.orgs
            O.inputs, O.hidden, O.outputs = x, h, out
            self._move(ctx, out)
            oi, ci, cpos, ctype = self.cell_positions()
            cr = ctx.size[oi]
            contacts = self._collide(ctx, oi, cpos, cr)
            self._photosynthesis(ctx, oi, ci, cpos)
            self._feed(ctx, oi, ci, cpos, cr)
            self._predation(ctx, out, oi, ci, contacts)
            org_gi = env.nearest_inside(env.index(O.pos))
            self._metabolism(ctx, out, org_gi)
            dead = self._mortality(ctx)
            mating = self._mating(ctx, out, oi, contacts, dead)
            self._develop(ctx, dead)
            self._reproduce(ctx, dead, mating)
            self._remove_dead(dead, ctx)
        else:
            self._photosynthesis(None, None, None, None)

        self._food_dynamics()
        env.step(self.tick)
        if len(self.orgs) < 5 and cfg.auto_reseed and self.tick % 50 == 0:
            from .presets import abiogenesis

            abiogenesis(self)
        if self.tick % 10 == 0:
            self.species.update_counts(self.orgs.species, self.tick)
            self._drain_species_events()
        if self.tick % cfg.stats_interval == 0:
            self._record_stats()

    # ------------------------------------------------------------------ derived state
    def _derive(self) -> SimpleNamespace:
        O, cfg = self.orgs, self.cfg
        tr = decode_traits(O.traits)
        size = tr["size"]
        area = size * size
        ct = O.cell_type.astype(np.int64)
        n = O.n_cells.astype(np.float64)
        ctx = SimpleNamespace(tr=tr, size=size, area=area, n=n)
        # Molecular phenotype from the Gene Lab (all ones for natural organisms).
        ctx.vm = O.vmult.astype(np.float64)
        ctx.photo = PHOTO[ct]
        ctx.feed = FEED[ct]
        ctx.motor = MOTOR[ct].sum(axis=1) * ctx.vm[:, VM_MOTOR]
        ctx.eyes = SENSE[ct].sum(axis=1)
        ctx.defense = DEFENSE[ct].sum(axis=1)
        ctx.storage = ((cfg.cell_storage * n + cfg.lipocyte_storage * STORAGE[ct].sum(axis=1)) * area
                       * ctx.vm[:, VM_STORE])
        ctx.upkeep = UPKEEP[ct].sum(axis=1) * area
        ctx.mass = n * area
        ctx.body_r = np.hypot(O.cell_local[..., 0], O.cell_local[..., 1]).max(axis=1) + size
        ctx.range = np.minimum(SENSE_BASE + SENSE_PER_EYE * ctx.eyes**0.7, SENSE_MAX) + ctx.body_r
        ctx.mature = O.n_cells >= O.bp_len
        return ctx

    # ------------------------------------------------------------------ 1. sense
    def _sense(self, ctx: SimpleNamespace, org_gi: np.ndarray) -> np.ndarray:
        O, env, F = self.orgs, self.env, self.food
        N = len(O)
        I = B.IDX
        x = np.zeros((N, B.N_IN), np.float32)
        x[:, I["bias"]] = 1.0
        x[:, I["energy"]] = np.clip(O.energy / np.maximum(ctx.storage, 1e-9), 0, 1)
        x[:, I["health"]] = O.health
        x[:, I["age"]] = np.clip(O.age / ctx.tr["lifespan"], 0, 1.5)
        x[:, I["maturity"]] = O.n_cells / np.maximum(O.bp_len, 1)
        x[:, I["light"]] = env.light.ravel()[org_gi]
        x[:, I["nutrient"]] = np.tanh(env.nutrients.ravel()[org_gi])
        x[:, I["pheromone"]] = np.tanh(2.0 * env.pheromone.ravel()[org_gi])
        rng_ = ctx.range
        max_r = float(rng_.max())
        heading = O.angle

        def relative(target: np.ndarray, rows: np.ndarray, dist: np.ndarray, key: str) -> None:
            rel = target - O.pos[rows]
            ang = np.arctan2(rel[:, 1], rel[:, 0]) - heading[rows]
            x[rows, I[f"{key}_near"]] = np.clip(1.0 - dist / rng_[rows], 0, 1)
            x[rows, I[f"{key}_sin"]] = np.sin(ang)
            x[rows, I[f"{key}_cos"]] = np.cos(ang)

        for kind, key in ((ALGAE, "plant"), (MEAT, "meat")):
            sel = np.nonzero(F.kind == kind)[0]
            if len(sel) == 0:
                continue
            fpos = F.pos[sel]
            d, j = cKDTree(fpos).query(O.pos, k=1, distance_upper_bound=max_r)
            ok = np.isfinite(d)
            ok[ok] &= d[ok] < rng_[ok]
            rows = np.nonzero(ok)[0]
            if len(rows):
                surface = np.maximum(d[rows] - ctx.body_r[rows], 0.0)
                relative(fpos[j[rows]], rows, surface, key)

        if N > 1:
            d, j = cKDTree(O.pos).query(O.pos, k=2, distance_upper_bound=max_r + 30.0)
            d1, j1 = d[:, 1], j[:, 1]
            ok = np.isfinite(d1)
            rows = np.nonzero(ok)[0]
            if len(rows):
                other = j1[rows]
                surface = np.maximum(d1[rows] - ctx.body_r[rows] - ctx.body_r[other], 0.0)
                close = surface < rng_[rows]
                rows, other, surface = rows[close], other[close], surface[close]
                relative(O.pos[other], rows, surface, "org")
                x[rows, I["org_kin"]] = np.exp(-trait_distance(O.traits[rows], O.traits[other]) / 0.08)
                x[rows, I["org_size"]] = np.tanh(np.log(ctx.mass[other] / ctx.mass[rows]))
                x[rows, I["org_diet"]] = 2.0 * ctx.tr["diet"][other] - 1.0

        for gx, gy, gain, key in (
            (env.light_gx, env.light_gy, 40.0, "light"),
            (env.nut_gx, env.nut_gy, 30.0, "nutrient"),
        ):
            vx, vy = gx.ravel()[org_gi], gy.ravel()[org_gi]
            strength = np.tanh(np.hypot(vx, vy) * gain)
            ang = np.arctan2(vy, vx) - heading
            x[:, I[f"{key}_grad_sin"]] = np.sin(ang) * strength
            x[:, I[f"{key}_grad_cos"]] = np.cos(ang) * strength

        x[:, I["pain"]] = O.pain
        freq = ctx.tr["clock_freq"]
        x[:, I["clock"]] = np.sin(2 * np.pi * self.tick * freq / max(1, self.cfg.day_length))
        fwd = O.vel[:, 0] * np.cos(heading) + O.vel[:, 1] * np.sin(heading)
        x[:, I["speed"]] = np.tanh(fwd * 3.0)
        return x

    # ------------------------------------------------------------------ 3. act (low-Reynolds swimming)
    def _move(self, ctx: SimpleNamespace, out: np.ndarray) -> None:
        O, cfg, rng = self.orgs, self.cfg, self.rng
        thrust = out[:, B.OUT["thrust"]].astype(np.float64)
        turn = out[:, B.OUT["turn"]].astype(np.float64)
        ctx.thrust, ctx.turn = thrust, turn
        heading = np.stack([np.cos(O.angle), np.sin(O.angle)], axis=1)
        # Stokes drag grows with the radius of the cluster (~sqrt(cells)), so bigger colonies
        # swim faster per flagellum. That is one proposed advantage of multicellularity.
        gamma = cfg.drag * ctx.size * np.sqrt(ctx.n)
        force = (thrust * ctx.motor * cfg.thrust_force)[:, None] * heading
        m = ctx.mass
        O.vel = (O.vel + force / m[:, None]) / (1.0 + gamma / m)[:, None]
        mean_r2 = (O.cell_local**2).sum(axis=-1).sum(axis=1) / ctx.n
        inertia = m * (mean_r2 + 0.5 * ctx.area)
        gamma_r = cfg.angular_drag * ctx.size * np.sqrt(ctx.n) * (1.0 + 0.3 * ctx.body_r**2)
        torque = turn * ctx.motor * cfg.turn_torque
        O.angvel = (O.angvel + torque / inertia) / (1.0 + gamma_r / inertia)
        # Brownian motion (Stokes-Einstein: D ~ kT / drag), scaled by absolute temperature.
        kT = (cfg.temperature + 273.15) / 293.15
        O.pos = O.pos + O.vel + rng.normal(0, 1, O.pos.shape) * (0.03 * np.sqrt(kT / gamma))[:, None]
        O.angle = O.angle + O.angvel + rng.normal(0, 1, len(O)) * 0.02 * np.sqrt(kT / gamma_r)
        O.angle = (O.angle + np.pi) % (2 * np.pi) - np.pi

    # ------------------------------------------------------------------ 4. collide
    def _collide(self, ctx, oi, cpos, cr):
        O, R = self.orgs, self.cfg.dish_radius
        N = len(O)
        disp = np.zeros((N, 2))
        d = np.hypot(cpos[:, 0], cpos[:, 1])
        over = d + cr - R
        hit = over > 0
        if hit.any():
            normal = cpos[hit] / np.maximum(d[hit], 1e-9)[:, None]
            corr = -normal * over[hit][:, None]
            cnt = np.bincount(oi[hit], minlength=N).astype(np.float64)
            s = _scatter2(N, oi[hit], corr)
            touched = cnt > 0
            disp[touched] += s[touched] / cnt[touched][:, None]
            O.vel[touched] *= 0.5
        contacts = (np.zeros(0, np.int64), np.zeros(0, np.int64))
        if len(cpos) > 1:
            pairs = cKDTree(cpos).query_pairs(r=2.0 * float(cr.max()) + 0.3, output_type="ndarray")
            if len(pairs):
                a, b = pairs[:, 0], pairs[:, 1]
                keep = oi[a] != oi[b]
                a, b = a[keep], b[keep]
                delta = cpos[b] - cpos[a]
                dist = np.maximum(np.hypot(delta[:, 0], delta[:, 1]), 1e-9)
                gap = dist - cr[a] - cr[b]
                touch = gap < 0.25
                a, b, delta, dist, gap = a[touch], b[touch], delta[touch], dist[touch], gap[touch]
                contacts = (a, b)
                overlap = np.maximum(-gap, 0.0)
                if overlap.any():
                    n = delta / dist[:, None]
                    ma, mb = ctx.mass[oi[a]], ctx.mass[oi[b]]
                    corr = 0.5 * overlap
                    disp -= _scatter2(N, oi[a], n * (corr * mb / (ma + mb))[:, None])
                    disp += _scatter2(N, oi[b], n * (corr * ma / (ma + mb))[:, None])
        O.pos = O.pos + np.clip(disp, -1.5, 1.5)
        return contacts

    # ------------------------------------------------------------------ 5. metabolism
    def _photosynthesis(self, ctx, oi, ci, cpos) -> None:
        """Photocytes and algae compete for the same dissolved nutrients (Michaelis-Menten uptake)."""
        cfg, env, F = self.cfg, self.env, self.food
        G2 = env.G * env.G
        nut = env.nutrients.ravel()
        K = cfg.michaelis_k
        p_idx = p_org = p_dem = ph = None
        if ctx is not None and len(oi):
            ph = ctx.photo[oi, ci]
            m = ph > 0
            if m.any():
                p_idx = env.nearest_inside(env.index(cpos[m]))
                p_org = oi[m]
                ph = ph[m] * ctx.area[p_org]
            else:
                ph = None
        a_ix = np.nonzero(F.kind == ALGAE)[0]
        a_idx = None
        if len(a_ix):
            a_idx = env.nearest_inside(env.index(F.pos[a_ix]))
        if p_idx is None and a_idx is None:
            return
        # Self-shading (Lambert-Beer): absorbers in the same patch of water share its light.
        absorb = np.zeros(G2)
        if p_idx is not None:
            absorb += np.bincount(p_idx, weights=ph, minlength=G2)
        if a_idx is not None:
            absorb += np.bincount(a_idx, weights=0.5 * F.energy[a_ix] / cfg.algae_max_energy, minlength=G2)
        light = env.light.ravel() * np.exp(-cfg.light_attenuation * absorb / (env.cs * env.cs))
        env.shading = absorb
        parts_idx, parts_dem = [], []
        if p_idx is not None:
            mm = nut[p_idx] / (K + nut[p_idx])
            p_dem = cfg.photosynthesis_rate * ph * light[p_idx] * mm * ctx.vm[p_org, VM_PHOTO]
            parts_idx.append(p_idx)
            parts_dem.append(p_dem)
        if a_idx is not None:
            E = F.energy[a_ix]
            mm = nut[a_idx] / (K + nut[a_idx])
            logistic = np.clip(1.0 - E / cfg.algae_max_energy, 0.0, 1.0)
            a_dem = cfg.algae_growth * light[a_idx] * mm * E * logistic
            parts_idx.append(a_idx)
            parts_dem.append(a_dem)
        idx = np.concatenate(parts_idx)
        dem = np.concatenate(parts_dem)
        total = np.bincount(idx, weights=dem, minlength=G2)
        scale = np.ones(G2)
        nz = total > 0
        scale[nz] = np.minimum(1.0, nut[nz] / total[nz])
        nut -= np.bincount(idx, weights=dem * scale[idx], minlength=G2)
        if p_idx is not None:
            got = p_dem * scale[p_idx]
            gain = _scatter(len(self.orgs), p_org, got)
            self.orgs.energy += gain
            self.orgs.photosynth += gain.astype(np.float32)
        if a_idx is not None:
            F.energy[a_ix] += a_dem * scale[a_idx]

    def _feed(self, ctx, oi, ci, cpos, cr) -> None:
        """Phagocytosis of algae and detritus, limited by digestive specialisation (diet)."""
        F, O, cfg, env = self.food, self.orgs, self.cfg, self.env
        if len(F) == 0:
            return
        fcap = ctx.feed[oi, ci]
        m = fcap > 0
        if not m.any():
            return
        mpos, morg, mfeed, mr = cpos[m], oi[m], fcap[m], cr[m]
        fr = food_radius(F.energy)
        k = min(4, len(F))
        d, j = cKDTree(F.pos).query(mpos, k=k, distance_upper_bound=float(mr.max() + fr.max() + 0.3))
        if k == 1:
            d, j = d[:, None], j[:, None]
        finite = np.isfinite(d)
        j = np.where(finite, j, 0)
        diet = ctx.tr["diet"][morg][:, None]
        eff_plant = cfg.plant_efficiency * (1.0 - diet) ** 1.2
        eff_meat = cfg.meat_efficiency * diet**1.2
        eff = np.where(F.kind[j] == ALGAE, eff_plant, eff_meat)
        valid = finite & (d <= mr[:, None] + fr[j] + 0.2) & (eff > 0.1)
        has = valid.any(axis=1)
        if not has.any():
            return
        first = valid.argmax(axis=1)
        rows = np.nonzero(has)[0]
        fj = j[rows, first[rows]]
        e = eff[rows, first[rows]]
        bite = cfg.eat_rate * mfeed[rows] * ctx.area[morg[rows]] * ctx.vm[morg[rows], VM_DIGEST]
        demand = np.bincount(fj, weights=bite, minlength=len(F))
        scale = np.ones(len(F))
        nz = demand > 0
        scale[nz] = np.minimum(1.0, F.energy[nz] / demand[nz])
        got = bite * scale[fj]
        F.energy -= np.bincount(fj, weights=got, minlength=len(F))
        gain = got * e
        eater = morg[rows]
        O.energy += _scatter(len(O), eater, gain)
        is_plant = F.kind[fj] == ALGAE
        O.eaten_plant += _scatter(len(O), eater[is_plant], gain[is_plant]).astype(np.float32)
        O.eaten_meat += _scatter(len(O), eater[~is_plant], gain[~is_plant]).astype(np.float32)
        env.add(env.nutrients, env.nearest_inside(env.index(F.pos[fj])), got - gain)

    def _predation(self, ctx, out, oi, ci, contacts) -> None:
        """Phagocytes of an organism whose ``attack`` output is positive bite the cells they touch."""
        a, b = contacts
        if len(a) == 0:
            return
        O, cfg, env = self.orgs, self.cfg, self.env
        N = len(O)
        attack = out[:, B.OUT["attack"]].astype(np.float64)
        biters, victims, strengths, spiked = [], [], [], []
        for p, q in ((a, b), (b, a)):
            op, oq = oi[p], oi[q]
            f = ctx.feed[op, ci[p]]
            m = (f > 0) & (attack[op] > 0)
            if not m.any():
                continue
            biters.append(op[m])
            victims.append(oq[m])
            strengths.append(cfg.attack_rate * f[m] * attack[op[m]] * ctx.area[op[m]])
            spiked.append(O.cell_type[oq[m], ci[q[m]]] == SPINOCYTE)
        if not biters:
            return
        biter = np.concatenate(biters)
        victim = np.concatenate(victims)
        strength = np.concatenate(strengths)
        spike = np.concatenate(spiked)
        # Spines: the bite fails and the attacker is wounded.
        if spike.any():
            O.health -= _scatter(N, biter[spike], cfg.spine_damage * strength[spike]) / ctx.mass
            O.pain += _scatter(N, biter[spike], np.ones(int(spike.sum()))).astype(np.float32)
            strength = np.where(spike, 0.0, strength)
        strength = strength / (1.0 + 0.5 * ctx.defense[victim])
        if cfg.size_refuge:
            # Gape limitation: prey much larger than the predator cannot be engulfed or bitten.
            ratio = ctx.mass[biter] / ctx.mass[victim]
            strength = strength * np.clip(2.0 * ratio - 0.5, 0.0, 1.0)
        demand = _scatter(N, victim, strength)
        scale = np.ones(N)
        nz = demand > 0
        scale[nz] = np.minimum(1.0, np.maximum(O.energy[nz], 0.0) / demand[nz])
        taken = strength * scale[victim]
        O.energy -= _scatter(N, victim, taken)
        eff = cfg.meat_efficiency * ctx.tr["diet"][biter] ** 1.2
        gain = taken * eff
        O.energy += _scatter(N, biter, gain)
        O.eaten_meat += _scatter(N, biter, gain).astype(np.float32)
        env.add(env.nutrients, env.nearest_inside(env.index(O.pos[victim])), taken - gain)
        wounded = demand > 0
        O.health[wounded] -= cfg.bite_damage * demand[wounded] / ctx.mass[wounded]
        O.pain[wounded] = 1.0
        O.attacker[victim] = O.id[biter]

    def _metabolism(self, ctx, out, org_gi) -> None:
        """Respiration returns matter to the medium: cost = k * M^0.75 * Q10 + activity."""
        O, cfg, env = self.orgs, self.cfg, self.env
        q10 = cfg.q10 ** ((cfg.temperature - 20.0) / 10.0)
        lifespan_gene = O.traits[:, T["lifespan"]].astype(np.float64)
        soma = 1.0 + 0.25 * lifespan_gene  # disposable-soma trade-off: long life costs maintenance
        basal = cfg.basal_metabolism * ctx.upkeep**cfg.kleiber_exponent * q10 * soma
        activity = cfg.movement_cost * ctx.motor * (np.abs(ctx.thrust) + 0.4 * np.abs(ctx.turn))
        pher = np.clip(out[:, B.OUT["pheromone"]].astype(np.float64), 0.0, 1.0)
        signal = pher * 0.02 * ctx.n
        signal_cost = signal * 0.05
        regen = np.where((O.energy > 0.25 * ctx.storage) & (O.health < 1.0), np.minimum(0.003, 1.0 - O.health), 0.0)
        regen_cost = regen * ctx.mass * 0.4
        cost = basal + activity + signal_cost + regen_cost
        paid = np.minimum(np.maximum(O.energy, 0.0), cost)
        O.energy -= paid
        starving = paid < cost - 1e-12
        O.health += np.where(starving, -0.004, regen)
        stress = ctx.vm[:, VM_STRESS]
        if (stress > 1.0).any():
            # Engineered strains with weaker ROS defences are damaged by bright light (photo-oxidative stress).
            O.health -= cfg.photodamage * env.light.ravel()[org_gi] * np.log2(np.maximum(stress, 1.0))
        np.minimum(O.health, 1.0, out=O.health)
        overflow = np.maximum(O.energy - ctx.storage, 0.0)
        O.energy -= overflow
        env.add(env.nutrients, org_gi, paid + overflow)
        if signal.any():
            env.add(env.pheromone, org_gi, signal)
        O.pain *= np.float32(0.85)
        O.age += 1
        O.dev_timer -= 1
        O.repro_timer -= 1

    # ------------------------------------------------------------------ 6. live and die
    def _mortality(self, ctx) -> np.ndarray:
        """Gompertz-Makeham hazard: mortality rises exponentially with age."""
        O = self.orgs
        L = ctx.tr["lifespan"]
        b = 6.0
        a = b / (L * (np.exp(b) - 1.0))
        hazard = 2e-6 + a * np.exp(b * O.age / L)
        aged = self.rng.random(len(O)) < hazard
        dead = (O.health <= 0.0) | aged
        self.counters["aged"] += int((aged & (O.health > 0)).sum())
        return dead

    def _remove_dead(self, dead: np.ndarray, ctx) -> None:
        O = self.orgs
        n_old = len(dead)
        if not dead.any():
            return
        idx = np.nonzero(dead)[0]
        oi, ci, cpos, _ = self.cell_positions()
        sel = np.isin(oi, idx)
        cell_org = oi[sel]
        per_cell = (O.energy[cell_org].clip(min=0) / O.n_cells[cell_org]) + self.cfg.cell_biomass * ctx.area[cell_org]
        self.add_food(cpos[sel], per_cell, MEAT)
        # Credit kills to predators that are still alive.
        killed = idx[(O.attacker[idx] >= 0) & (O.health[idx] <= 0)]
        for att in O.attacker[killed]:
            j = np.nonzero(O.id == att)[0]
            if len(j):
                O.kills[j[0]] += 1
        self.counters["killed"] += len(killed)
        self.counters["kills"] += len(killed)
        self.counters["starved"] += int(((O.health[idx] <= 0) & (O.attacker[idx] < 0)).sum())
        self.counters["deaths"] += len(idx)
        if len(killed) and self.records["first_kill"] is None:
            self.records["first_kill"] = self.tick
            self.log_event("predation", "First successful predation: an organism was hunted down and eaten.")
        keep = np.ones(len(O), bool)
        keep[:n_old] = ~dead
        O.keep(keep)

    # ------------------------------------------------------------------ 7. develop and reproduce
    def _develop(self, ctx, dead) -> None:
        """Embryonic growth: divide and differentiate along the body-plan genes, one cell at a time."""
        O, cfg = self.orgs, self.cfg
        cell_cost = cfg.cell_biomass * ctx.area
        reserve = ctx.tr["growth_reserve"] * ctx.storage
        grow = (~dead) & (~ctx.mature) & (O.dev_timer <= 0) & (O.energy >= cell_cost + reserve)
        for i in np.nonzero(grow)[0]:
            k = int(O.n_cells[i])
            p = int(np.clip(O.bp_parent[i, k], 0, k - 1))
            new_hex = place_cell(O.cell_hex[i, :k], O.cell_hex[i, p], int(O.bp_dir[i, k]) % 6)
            size = float(ctx.size[i])
            old_com = hex_to_xy(O.cell_hex[i, :k], CELL_SPACING * size).mean(axis=0)
            hexes = np.vstack([O.cell_hex[i, :k], new_hex[None, :]])
            types = O.bp_type[i, : k + 1]
            local, dirs = local_geometry(hexes, types, size)
            new_com = hex_to_xy(hexes, CELL_SPACING * size).mean(axis=0)
            shift = new_com - old_com
            c, s = np.cos(O.angle[i]), np.sin(O.angle[i])
            O.pos[i] += (c * shift[0] - s * shift[1], s * shift[0] + c * shift[1])
            O.cell_hex[i, : k + 1] = hexes
            O.cell_type[i, : k + 1] = types
            O.cell_local[i, : k + 1] = local
            O.cell_dir[i, : k + 1] = dirs
            O.n_cells[i] = k + 1
            O.energy[i] -= cell_cost[i]
            O.dev_timer[i] = int(round(cfg.growth_interval / max(float(ctx.vm[i, VM_GROWTH]), 0.02)))
            if k + 1 > self.records["max_cells"]:
                self.records["max_cells"] = k + 1
                sp = self.species.species.get(int(O.species[i]))
                self.log_event(
                    "multicellularity",
                    f"New record: a {k + 1}-celled body developed ({sp.name if sp else 'unknown'}).",
                    cells=k + 1,
                    species=int(O.species[i]),
                )

    def _mating(self, ctx, out, oi, contacts, dead) -> list[tuple[int, int]]:
        cfg, O = self.cfg, self.orgs
        a, b = contacts
        if not cfg.sexual_reproduction or len(a) == 0:
            return []
        willing = out[:, B.OUT["mate"]] > 0
        ready = (
            (~dead)
            & ctx.mature
            & willing
            & (O.energy >= 0.5 * ctx.tr["repro_threshold"] * ctx.storage)
            & (O.repro_timer <= 0)
            & (O.age >= cfg.min_repro_age)
        )
        oa, ob = oi[a], oi[b]
        m = ready[oa] & ready[ob]
        if not m.any():
            return []
        pairs = np.unique(np.sort(np.stack([oa[m], ob[m]], axis=1), axis=1), axis=0)
        compatible = trait_distance(O.traits[pairs[:, 0]], O.traits[pairs[:, 1]]) < cfg.mate_compatibility
        used: set[int] = set()
        chosen = []
        for p, q in pairs[compatible]:
            if p in used or q in used:
                continue
            used.update((int(p), int(q)))
            chosen.append((int(p), int(q)))
        return chosen

    def _reproduce(self, ctx, dead, mating) -> None:
        O, cfg, rng = self.orgs, self.cfg, self.rng
        room = cfg.max_organisms - (len(O) - int(dead.sum()))
        if room <= 0:
            return
        in_pair = np.zeros(len(O), bool)
        for p, q in mating:
            in_pair[[p, q]] = True
        ready = (
            (~dead)
            & (~in_pair)
            & ctx.mature
            & (O.energy >= ctx.tr["repro_threshold"] * ctx.storage)
            & (O.repro_timer <= 0)
            & (O.age >= cfg.min_repro_age)
        )
        parents = np.nonzero(ready)[0]
        if len(parents) > room:
            parents = rng.choice(parents, room, replace=False)
        room -= len(parents)
        invest = ctx.tr["offspring_investment"]
        if len(parents):
            # Fission: the parent pays for the zygote cell plus an endowment from its spare reserve.
            kids = mutate(rng, O.genomes(parents), cfg.mutation_scale)
            zygote, _ = self.body_cost(kids, developed=False)
            spare = np.maximum(O.energy[parents] - zygote, 0.0)
            self._birth(kids, parents, zygote + invest[parents] * spare, zygote, None)
        if mating and room > 0:
            mating = mating[:room]
            pa = np.array([p for p, _ in mating])
            pb = np.array([q for _, q in mating])
            kids = mutate(rng, recombine(rng, O.genomes(pa), O.genomes(pb)), cfg.mutation_scale)
            zygote, _ = self.body_cost(kids, developed=False)
            # Each mate pays half the zygote and half its usual endowment.
            pay_a = 0.5 * zygote + 0.5 * invest[pa] * np.maximum(O.energy[pa] - 0.5 * zygote, 0.0)
            pay_b = 0.5 * zygote + 0.5 * invest[pb] * np.maximum(O.energy[pb] - 0.5 * zygote, 0.0)
            self._birth(kids, pa, pay_a, zygote, (pb, pay_b))

    def _birth(self, kids: Genomes, pa: np.ndarray, pay_a: np.ndarray, zygote: np.ndarray, partner) -> None:
        O, cfg, rng = self.orgs, self.cfg, self.rng
        invest = pay_a.copy()
        affordable = pay_a <= O.energy[pa]
        if partner is not None:
            invest = invest + partner[1]
            affordable &= partner[1] <= O.energy[partner[0]]
        ok = affordable & (invest - zygote >= 0.1)
        if not ok.any():
            return
        kids = kids.take(np.nonzero(ok)[0])
        pa, inv_a, invest, zygote = pa[ok], pay_a[ok], invest[ok], zygote[ok]
        O.energy[pa] -= inv_a
        growth_a = np.maximum(O.vmult[pa, VM_GROWTH].astype(np.float64), 0.02)
        O.repro_timer[pa] = np.round(cfg.repro_cooldown / growth_a).astype(np.int32)
        O.children[pa] += 1
        if partner is not None:
            pb, inv_b = partner[0][ok], partner[1][ok]
            O.energy[pb] -= inv_b
            growth_b = np.maximum(O.vmult[pb, VM_GROWTH].astype(np.float64), 0.02)
            O.repro_timer[pb] = np.round(cfg.repro_cooldown / growth_b).astype(np.int32)
            O.children[pb] += 1
            self.counters["matings"] += len(pb)
        size_parent = decode_traits(O.traits[pa])["size"]
        body_r = np.hypot(O.cell_local[pa, :, 0], O.cell_local[pa, :, 1]).max(axis=1) + size_parent
        ang = rng.uniform(-np.pi, np.pi, len(pa))
        offset = (body_r + decode_traits(kids.traits)["size"] + 0.3)[:, None] * np.stack(
            [np.cos(ang), np.sin(ang)], axis=1
        )
        pos = O.pos[pa] + offset
        r = np.hypot(pos[:, 0], pos[:, 1])
        lim = cfg.dish_radius - 2.0
        pos *= np.where(r > lim, lim / np.maximum(r, 1e-9), 1.0)[:, None]
        species = self.species.assign(kids, O.species[pa], self.tick)
        gen = O.generation[pa] + 1
        if partner is not None:
            gen = np.maximum(gen, O.generation[partner[0][ok]] + 1)
        # Engineered genes are inherited from the (first) parent, so strains can be followed through time.
        self.spawn(kids, pos, invest - zygote, species, parents=O.id[pa], generation=gen, angle=ang,
                   strain=O.strain[pa], vmult=O.vmult[pa])
        self.counters["births"] += len(kids)
        g = int(gen.max())
        if g > self.records["max_generation"]:
            self.records["max_generation"] = g

    # ------------------------------------------------------------------ 8. ecology
    def _food_dynamics(self) -> None:
        F, cfg, env, rng = self.food, self.cfg, self.env, self.rng
        if len(F):
            rate = np.where(F.kind == MEAT, cfg.meat_decay, cfg.algae_decay)
            loss = F.energy * rate
            F.energy -= loss
            F.age += 1
            gi = env.nearest_inside(env.index(F.pos))
            env.add(env.nutrients, gi, loss)
            gone = F.energy < 0.02
            if gone.any():
                env.add(env.nutrients, gi[gone], np.maximum(F.energy[gone], 0.0))
                F.keep(~gone)
        # Algae seeding: half disperse near mature algae, half land anywhere.
        lam = cfg.algae_seed_rate * env.day_factor * cfg.light_intensity
        n_seed = min(int(rng.poisson(max(lam, 0.0))), max(0, cfg.max_food - len(F)))
        if n_seed <= 0:
            return
        pos = self.random_positions(n_seed, margin=3.0)
        mature = np.nonzero((F.kind == ALGAE) & (F.energy > 1.0))[0]
        if len(mature):
            near = rng.random(n_seed) < 0.5
            src = rng.choice(mature, int(near.sum()))
            pos[near] = F.pos[src] + rng.normal(0, 4.0, (len(src), 2))
            r = np.hypot(pos[:, 0], pos[:, 1])
            lim = cfg.dish_radius - 2.0
            pos *= np.where(r > lim, lim / np.maximum(r, 1e-9), 1.0)[:, None]
        gi = env.nearest_inside(env.index(pos))
        nut = env.nutrients.ravel()
        light = env.light.ravel()[gi]
        mm = nut[gi] / (cfg.michaelis_k + nut[gi])
        seed_e = np.minimum(cfg.algae_seed_energy, 0.4 * nut[gi])
        accept = (rng.random(n_seed) < np.clip(light * mm * 1.5, 0, 1)) & (seed_e > 0.02)
        if not accept.any():
            return
        gi, seed_e, pos = gi[accept], seed_e[accept], pos[accept]
        # Several seeds in one grid cell must not overdraw it.
        demand = np.bincount(gi, weights=seed_e, minlength=env.G * env.G)
        scale = np.ones_like(demand)
        nz = demand > 0
        scale[nz] = np.minimum(1.0, 0.8 * nut[nz] / demand[nz])
        seed_e = seed_e * scale[gi]
        nut -= np.bincount(gi, weights=seed_e, minlength=env.G * env.G)
        F.append(pos=pos, energy=seed_e, kind=np.full(len(pos), ALGAE), age=np.zeros(len(pos)))

    # ------------------------------------------------------------------ bookkeeping
    def _drain_species_events(self) -> None:
        reg = self.species
        for _tick, kind, data in reg.events:
            if kind == "extinction" and data.get("peak", 0) >= 5:
                self.log_event("extinction", f"{data['name']} went extinct (peak population {data['peak']}).",
                               species=data["species"], peak=data["peak"])
        reg.events.clear()
        for sp in reg.species.values():
            if sp.count >= 5 and not sp.meta.get("announced") and sp.parent > 0:
                sp.meta["announced"] = True
                parent = reg.species.get(sp.parent)
                self.log_event(
                    "speciation",
                    f"New species established: {sp.name} ({sp.cells} cells), descended from "
                    f"{parent.name if parent else 'unknown'}.",
                    species=sp.id,
                    parent=sp.parent,
                )

    def trophic_roles(self) -> np.ndarray:
        """0 autotroph, 1 herbivore, 2 omnivore, 3 carnivore."""
        O = self.orgs
        if len(O) == 0:
            return np.zeros(0, np.int8)
        ct = O.cell_type.astype(np.int64)
        photo = PHOTO[ct].sum(axis=1)
        feed = FEED[ct].sum(axis=1)
        diet = decode_traits(O.traits)["diet"]
        role = np.where(diet < 0.35, 1, np.where(diet > 0.65, 3, 2))
        return np.where((photo >= feed) & (photo > 0.5), 0, role).astype(np.int8)

    def _record_stats(self) -> None:
        O, F, env = self.orgs, self.food, self.env
        N = len(O)
        tr = decode_traits(O.traits) if N else None
        roles = self.trophic_roles()
        counts = np.bincount(roles, minlength=4) if N else np.zeros(4, int)
        types = O.cell_type[O.cell_type >= 0].astype(np.int64)
        type_counts = np.bincount(types, minlength=N_TYPES) if len(types) else np.zeros(N_TYPES, int)
        size = tr["size"] if N else np.zeros(0)
        structure = float((O.n_cells * size**2).sum() * self.cfg.cell_biomass)
        algae = F.kind == ALGAE
        alive = len(self.species.alive())
        self.records["max_species"] = max(self.records["max_species"], alive)
        sample = {
            "tick": self.tick,
            "population": N,
            "cells": int(O.n_cells.sum()),
            "species": alive,
            "algae": int(algae.sum()),
            "algae_biomass": round(float(F.energy[algae].sum()), 2),
            "meat_biomass": round(float(F.energy[~algae].sum()), 2),
            "nutrient_biomass": round(float(env.nutrients.sum()), 2),
            "organism_biomass": round(float(O.energy.sum()) + structure, 2),
            "mean_cells": round(float(O.n_cells.mean()), 3) if N else 0.0,
            "max_cells": int(O.n_cells.max()) if N else 0,
            "multicellular_frac": round(float((O.n_cells > 1).mean()), 3) if N else 0.0,
            "mean_diet": round(float(tr["diet"].mean()), 3) if N else 0.0,
            "autotrophs": int(counts[0]),
            "herbivores": int(counts[1]),
            "omnivores": int(counts[2]),
            "carnivores": int(counts[3]),
            "mean_generation": round(float(O.generation.mean()), 2) if N else 0.0,
            "max_generation": int(O.generation.max()) if N else 0,
            "mean_size": round(float(size.mean()), 3) if N else 0.0,
            "mean_mutation_rate": round(float(tr["mutation_rate"].mean()), 4) if N else 0.0,
            "mean_lifespan": round(float(tr["lifespan"].mean()), 1) if N else 0.0,
            "cell_types": type_counts.tolist(),
            "light": round(float(env.day_factor), 3),
            **{k: int(v) for k, v in self.counters.items()},
        }
        if self.strains:
            ids, cnt = np.unique(O.strain[O.strain > 0], return_counts=True)
            present = dict(zip(ids.tolist(), cnt.tolist(), strict=True))
            sample["strains"] = {str(sid): int(present.get(sid, 0)) for sid in self.strains}
        for k, v in self.counters.items():
            self.totals[k] += v
            self.counters[k] = 0
        self.history.append(sample)

    def summary(self) -> dict:
        last = self.history[-1] if self.history else {}
        return {
            "tick": self.tick,
            "day": self.tick / max(1, self.cfg.day_length),
            "population": len(self.orgs),
            "food": len(self.food),
            "species_alive": len(self.species.alive()),
            "species_total": len(self.species.species),
            "records": dict(self.records),
            "totals": dict(self.totals),
            "biomass": round(self.total_biomass(), 3),
            "expected_biomass": round(self.expected_biomass, 3),
            "last": last,
        }

    # ================================================================== persistence
    def save(self, path_or_file) -> None:
        """Write a snapshot (.npz). The format has no pickles, so files from strangers are safe to load."""
        env = self.env
        reg_meta, reg_arrays = self.species.state()
        meta = {
            "format": SNAPSHOT_FORMATS[0],
            "version": SNAPSHOT_VERSION,
            "tick": self.tick,
            "config": self.cfg.to_dict(),
            "rng": self.rng.bit_generator.state,
            "next_org_id": self.next_org_id,
            "expected_biomass": self.expected_biomass,
            "env": {
                "patch_time": env.patch_time,
                "last_light_tick": env._last_light_tick,
                "patches": {k: v.tolist() for k, v in env.patches.items()},
            },
            "counters": self.counters,
            "species": reg_meta,
            "history": list(self.history)[-1500:],
            "events": list(self.events),
            "event_seq": self.event_seq,
            "records": self.records,
            "totals": self.totals,
            "traits": [t.name for t in TRAITS],
            "strains": list(self.strains.values()),
            "next_strain_id": self.next_strain_id,
        }
        arrays = {
            **self.orgs.state("org_"),
            **self.food.state("food_"),
            "env_nutrients": env.nutrients,
            "env_pheromone": env.pheromone,
            "env_nut_gx": env.nut_gx,
            "env_nut_gy": env.nut_gy,
            **reg_arrays,
        }
        np.savez_compressed(path_or_file, meta=np.frombuffer(json.dumps(meta).encode("utf-8"), np.uint8), **arrays)

    @classmethod
    def load(cls, path_or_file) -> World:
        with np.load(path_or_file, allow_pickle=False) as data:
            arrays = {k: data[k] for k in data.files}
        meta = json.loads(bytes(arrays.pop("meta")).decode("utf-8"))
        if meta.get("format") not in SNAPSHOT_FORMATS or int(meta.get("version", 0)) > SNAPSHOT_VERSION:
            raise ValueError("not a compatible Lifesynth Cell snapshot")
        cfg = WorldConfig.from_dict(meta["config"])
        world = cls(cfg, seed_life=False)
        world.tick = int(meta["tick"])
        world.rng.bit_generator.state = meta["rng"]
        world.next_org_id = int(meta["next_org_id"])
        world.expected_biomass = float(meta["expected_biomass"])
        world.orgs.load(arrays, "org_")
        world.food.load(arrays, "food_")
        G = world.env.G
        for name in ("nutrients", "pheromone", "nut_gx", "nut_gy"):
            arr = np.asarray(arrays[f"env_{name}"], np.float64)
            if arr.shape != (G, G):
                raise ValueError("snapshot grid does not match grid_size")
            setattr(world.env, name, arr.copy())
        env_meta = meta["env"]
        world.env.patch_time = float(env_meta["patch_time"])
        world.env.patches = {k: np.asarray(v, np.float64) for k, v in env_meta["patches"].items()}
        world.species = SpeciesRegistry.from_state(meta["species"], arrays)
        world.history.extend(meta.get("history", []))
        world.events.extend(meta.get("events", []))
        world.event_seq = int(meta.get("event_seq", 0))
        world.records.update(meta.get("records", {}))
        world.totals.update(meta.get("totals", {}))
        world.counters.update(meta.get("counters", {}))
        world.strains = {int(s["id"]): s for s in meta.get("strains", [])}
        world.next_strain_id = int(meta.get("next_strain_id", 1))
        last = env_meta.get("last_light_tick")
        world.env._last_light_tick = None if last is None else int(last)
        world.env.compute_light(world.tick if last is None else int(last))
        return world
