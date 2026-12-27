"""The seven cell types that organisms are built from.

Every organism starts life as a single *protocyte*, an undifferentiated generalist
that photosynthesises, swims and eats, all of it poorly. Specialised cell types do one
job at full efficiency. Colonies that divide labour between specialists can outcompete
generalists, which is the division-of-labour argument for multicellularity (Kirk 2005,
"A twelve-step program for evolving multicellularity and a division of labor").

Contributors adding a cell type should:
1. append it to ``CELL_TYPES`` (ids must stay contiguous and stable),
2. model it in ``blender/build_models.py`` (``MODEL_BUILDERS``),
3. describe the biology in ``docs/biology.md``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class CellType:
    id: int
    key: str
    name: str
    role: str
    analogue: str  # a real biological structure this cell type is modelled on
    photo: float = 0.0  # photosynthetic capacity
    motor: float = 0.0  # flagellar thrust capacity
    feed: float = 0.0  # phagocytosis / biting capacity
    sense: float = 0.0  # extension of perception range
    defense: float = 0.0  # spines that punish attackers
    storage: float = 0.0  # extra energy-reserve capacity (lipid droplets)
    upkeep: float = 1.0  # relative maintenance cost (Kleiber-scaled per organism)
    # Okabe-Ito colour-blind-safe palette (Wong 2011), one hue per type;
    # each type also has its own 3D shape and legend symbol, so colour is
    # never the only cue. Keep in step with the fallback colours in
    # frontend/src/render/models.js.
    color: str = "#ffffff"


CELL_TYPES: list[CellType] = [
    CellType(
        0, "protocyte", "Protocyte", "Undifferentiated generalist: weak photosynthesis, swimming and feeding",
        "Chlamydomonas-like ancestral unicell", photo=0.15, motor=0.32, feed=0.32, upkeep=1.0, color="#E69F00",
    ),
    CellType(
        1, "photocyte", "Photocyte", "Photosynthesis: fixes dissolved nutrients into biomass using light",
        "Chloroplast-rich somatic cell (Volvox)", photo=1.0, upkeep=0.6, color="#009E73",
    ),
    CellType(
        2, "flagellocyte", "Flagellocyte", "Locomotion: beats a flagellum to swim at low Reynolds number",
        "Flagellated somatic cell / choanocyte", motor=1.0, upkeep=1.1, color="#56B4E9",
    ),
    CellType(
        3, "phagocyte", "Phagocyte", "Feeding: engulfs food particles and bites other organisms",
        "Cytostome / phagocytic cell", feed=1.0, upkeep=1.0, color="#CC79A7",
    ),
    CellType(
        4, "oculocyte", "Oculocyte", "Sensing: eyespot and chemoreceptors extend perception range",
        "Euglena stigma (eyespot) + chemoreceptors", sense=1.0, upkeep=1.3, color="#0072B2",
    ),
    CellType(
        5, "spinocyte", "Spinocyte", "Defence: spines damage attackers and blunt predation",
        "Spines / extrusomes (e.g. trichocysts)", defense=1.0, upkeep=1.25, color="#D55E00",
    ),
    CellType(
        6, "lipocyte", "Lipocyte", "Storage: lipid droplets enlarge the energy reserve",
        "Lipid-storing cell (adipocyte analogue)", storage=1.0, upkeep=0.45, color="#F0E442",
    ),
]

N_TYPES = len(CELL_TYPES)
PROTOCYTE, PHOTOCYTE, FLAGELLOCYTE, PHAGOCYTE, OCULOCYTE, SPINOCYTE, LIPOCYTE = range(N_TYPES)


def _table(attr: str) -> np.ndarray:
    # One extra trailing zero row so that index -1 ("no cell") looks up zeros.
    return np.array([getattr(c, attr) for c in CELL_TYPES] + [0.0], dtype=np.float64)


PHOTO = _table("photo")
MOTOR = _table("motor")
FEED = _table("feed")
SENSE = _table("sense")
DEFENSE = _table("defense")
STORAGE = _table("storage")
UPKEEP = _table("upkeep")


def describe() -> list[dict]:
    return [asdict(c) for c in CELL_TYPES]
