"""World parameters.

Every parameter carries metadata (description, group, range, and whether it can be changed
while the world runs). The frontend builds its control panel from ``WorldConfig.schema()``,
so a new parameter shows up in the UI automatically.
"""

from __future__ import annotations

import json
from dataclasses import MISSING, asdict, dataclass, field, fields
from pathlib import Path
from typing import Any


def P(default, desc: str, group: str, lo=None, hi=None, live: bool = False, step=None, unit: str = ""):
    return field(
        default=default,
        metadata={"desc": desc, "group": group, "min": lo, "max": hi, "live": live, "step": step, "unit": unit},
    )


@dataclass
class WorldConfig:
    # ------------------------------------------------------------------ world
    seed: int = P(7, "Random seed. The same seed and config give the same history.", "world")
    preset: str = P(
        "ecosystem",
        "Starting community: 'ecosystem' (designed archetypes + LUCA), 'primordial' (unicellular LUCA only) "
        "or 'predator_prey'.",
        "world",
    )
    dish_radius: float = P(150.0, "Radius of the virtual petri dish (1 unit = 1 cell radius).", "world", 60, 400)
    grid_size: int = P(96, "Resolution of the chemical/light fields.", "world", 32, 256)
    total_biomass: float = P(
        12000.0, "Total matter in the closed dish: dissolved nutrients + food + organisms.", "world", 1000, 50000
    )
    initial_organisms: int = P(140, "Organisms seeded at t=0.", "world", 0, 2000)
    initial_algae: int = P(700, "Algae particles seeded at t=0.", "world", 0, 5000)
    max_organisms: int = P(1400, "Hard population cap (performance guard).", "world", 50, 10000)
    max_food: int = P(3500, "Cap on algae + detritus particles.", "world", 100, 20000)
    auto_reseed: bool = P(
        True, "If life goes extinct, re-seed ancestral cells ('abiogenesis').", "world", live=True
    )

    # ------------------------------------------------------------------ light (energy source)
    light_intensity: float = P(1.0, "Sunlight intensity.", "light", 0.0, 2.0, live=True, step=0.05)
    day_length: int = P(1800, "Ticks per day/night cycle.", "light", 200, 20000, live=True, step=100)
    night_light: float = P(0.08, "Light level at midnight relative to noon.", "light", 0.0, 1.0, live=True, step=0.02)
    light_pattern: str = P("patches", "Spatial light pattern: 'uniform', 'gradient' or 'patches'.", "light")
    light_patch_speed: float = P(1.0, "Drift speed of bright patches.", "light", 0.0, 5.0, live=True, step=0.1)
    light_attenuation: float = P(
        2.0, "Self-shading coefficient k (Lambert-Beer): photosynthesisers in one patch share its light.", "light",
        0.0, 10.0, live=True, step=0.1,
    )

    # ------------------------------------------------------------------ chemistry
    nutrient_diffusion: float = P(
        0.18, "Diffusion coefficient of dissolved nutrients (Fick's law).", "chemistry", 0.0, 0.24, live=True,
        step=0.01,
    )
    michaelis_k: float = P(
        0.35, "Half-saturation constant K for nutrient uptake (Michaelis-Menten / Monod).", "chemistry", 0.01, 5.0,
        live=True, step=0.05,
    )
    pheromone_diffusion: float = P(0.2, "Pheromone diffusion coefficient.", "chemistry", 0.0, 0.24, live=True)
    pheromone_decay: float = P(0.02, "Pheromone decay per tick.", "chemistry", 0.0, 0.5, live=True)

    # ------------------------------------------------------------------ producers & decomposers
    algae_growth: float = P(
        0.03, "Max relative growth rate of algae (logistic growth).", "ecology", 0.0, 0.05, live=True, step=0.001
    )
    algae_max_energy: float = P(2.0, "Carrying capacity of a single algae particle.", "ecology", 0.5, 10.0)
    algae_seed_rate: float = P(3.0, "New algae seeds per tick at full light.", "ecology", 0.0, 20.0, live=True)
    algae_seed_energy: float = P(0.25, "Biomass of a new algae seed.", "ecology", 0.05, 2.0)
    algae_decay: float = P(0.0003, "Natural decay of algae (returns nutrients).", "ecology", 0.0, 0.01)
    meat_decay: float = P(
        0.0015, "Decomposition rate of detritus/corpses into nutrients.", "ecology", 0.0, 0.05, live=True,
        step=0.0005,
    )

    # ------------------------------------------------------------------ physiology
    temperature: float = P(
        20.0, "Temperature in C. Metabolism scales by Q10^((T-20)/10).", "physiology", 0.0, 40.0, live=True,
        step=0.5, unit="C",
    )
    q10: float = P(2.0, "Q10 temperature coefficient of metabolism.", "physiology", 1.0, 4.0, live=True, step=0.1)
    basal_metabolism: float = P(
        0.0022, "Kleiber coefficient k in cost = k * M^0.75 per tick.", "physiology", 0.0, 0.02, live=True,
        step=0.0002,
    )
    kleiber_exponent: float = P(0.75, "Allometric exponent of metabolic scaling.", "physiology", 0.5, 1.0)
    photosynthesis_rate: float = P(
        0.016, "Biomass fixed per photocyte per tick at full light and nutrients.", "physiology", 0.0, 0.05,
        live=True, step=0.0005,
    )
    cell_biomass: float = P(0.6, "Structural biomass of one unit-size cell.", "physiology", 0.2, 5.0)
    cell_storage: float = P(3.0, "Energy reserve capacity per cell.", "physiology", 0.5, 10.0)
    lipocyte_storage: float = P(5.0, "Extra reserve per lipocyte.", "physiology", 0.0, 20.0)
    growth_interval: int = P(40, "Minimum ticks between two cell divisions during development.", "physiology", 1, 500)
    eat_rate: float = P(0.06, "Biomass a phagocyte can ingest per tick.", "physiology", 0.0, 0.5)
    attack_rate: float = P(0.04, "Biomass a phagocyte can bite from prey per tick.", "physiology", 0.0, 0.5)
    bite_damage: float = P(0.5, "Tissue damage per unit of biomass bitten (relative to body mass).", "physiology",
                           0.0, 5.0, live=True)
    size_refuge: bool = P(True, "Gape limitation: prey over 4x the predator's mass cannot be bitten.", "physiology",
                          live=True)
    photodamage: float = P(
        0.002, "Health lost per tick at full light per doubling of ROS (Gene Lab strains with weak ROS defence).",
        "physiology", 0.0, 0.05, live=True, step=0.0005,
    )
    spine_damage: float = P(0.6, "Damage reflected to an attacker that bites a spinocyte.", "physiology", 0.0, 5.0)
    plant_efficiency: float = P(
        0.6, "Max assimilation efficiency for algae (herbivores).", "physiology", 0.05, 1.0, live=True
    )
    meat_efficiency: float = P(
        0.85, "Max assimilation efficiency for meat (carnivores).", "physiology", 0.05, 1.0, live=True
    )
    movement_cost: float = P(0.0015, "Energy cost per unit of flagellar effort.", "physiology", 0.0, 0.02)
    min_repro_age: int = P(150, "Minimum age before reproduction.", "physiology", 0, 5000)
    repro_cooldown: int = P(160, "Ticks between two reproductions.", "physiology", 0, 5000)

    # ------------------------------------------------------------------ evolution
    mutation_scale: float = P(
        1.0, "Multiplier on every lineage's evolved mutation rate.", "evolution", 0.0, 5.0, live=True, step=0.1
    )
    speciation_threshold: float = P(
        0.09, "Genetic distance from the founder genome that defines a new species.", "evolution", 0.02, 1.0,
        live=True, step=0.01,
    )
    sexual_reproduction: bool = P(True, "Allow mating and recombination between compatible organisms.", "evolution",
                                  live=True)
    mate_compatibility: float = P(
        0.12, "Max trait distance for two organisms to mate (reproductive isolation).", "evolution", 0.0, 1.0,
        live=True,
    )

    # ------------------------------------------------------------------ physics (low Reynolds number)
    thrust_force: float = P(0.25, "Force per unit of flagellar capacity.", "physics", 0.0, 2.0, live=True)
    turn_torque: float = P(0.25, "Torque per unit of flagellar capacity.", "physics", 0.0, 2.0, live=True)
    drag: float = P(0.4, "Viscous (Stokes) drag coefficient.", "physics", 0.01, 5.0, live=True)
    angular_drag: float = P(0.5, "Rotational drag coefficient.", "physics", 0.01, 5.0, live=True)

    # ------------------------------------------------------------------ bookkeeping
    stats_interval: int = P(30, "Ticks between two statistics samples.", "world", 1, 1000)

    # ---------------------------------------------------------------- helpers
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorldConfig:
        cfg = cls()
        cfg.update(data, live_only=False)
        return cfg

    @classmethod
    def from_file(cls, path: str | Path) -> WorldConfig:
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            data = json.loads(text)
        else:
            try:
                import tomllib  # type: ignore[import-not-found]
            except ModuleNotFoundError:  # Python 3.10
                import tomli as tomllib  # type: ignore[no-redef]
            data = tomllib.loads(text)
        # Allow either a flat file or one with a [world] table.
        flat: dict[str, Any] = {}
        for key, value in data.items():
            if isinstance(value, dict):
                flat.update(value)
            else:
                flat[key] = value
        return cls.from_dict(flat)

    def update(self, changes: dict[str, Any], live_only: bool = True) -> dict[str, Any]:
        """Validate and apply ``changes``. Returns the values actually applied."""
        applied: dict[str, Any] = {}
        by_name = {f.name: f for f in fields(self)}
        for key, value in changes.items():
            f = by_name.get(key)
            if f is None:
                raise KeyError(f"unknown parameter '{key}'")
            meta = f.metadata
            if live_only and not meta.get("live"):
                raise PermissionError(f"parameter '{key}' cannot be changed while the world runs")
            default = f.default if f.default is not MISSING else None
            if isinstance(default, bool):
                value = bool(value)
            elif isinstance(default, int):
                value = int(round(float(value)))
            elif isinstance(default, float):
                value = float(value)
            elif isinstance(default, str):
                value = str(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if meta.get("min") is not None:
                    value = max(meta["min"], value)
                if meta.get("max") is not None:
                    value = min(meta["max"], value)
            setattr(self, key, value)
            applied[key] = value
        return applied

    def schema(self) -> list[dict[str, Any]]:
        out = []
        for f in fields(self):
            m = dict(f.metadata)
            value = getattr(self, f.name)
            out.append(
                {
                    "name": f.name,
                    "type": type(value).__name__,
                    "value": value,
                    "default": f.default,
                    **m,
                }
            )
        return out
