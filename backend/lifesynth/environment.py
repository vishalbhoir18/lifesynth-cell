"""The abiotic environment: light, dissolved nutrients and pheromones.

* **Light** is the only external energy input. It follows a day/night cycle
  (circadian forcing) and a spatial pattern of drifting bright patches, which makes
  the habitat heterogeneous and keeps niches changing.
* **Nutrients** are inorganic matter dissolved in the medium. They are fixed into
  biomass by photosynthesis and returned by respiration, egestion and decomposition,
  so the dish is a closed nutrient cycle. They spread by diffusion (Fick's second
  law, ``dC/dt = D * laplacian(C)``) using a flux scheme that conserves mass exactly.
* **Pheromones** are secreted signals that diffuse and decay (chemical communication,
  quorum-sensing-like coordination).

Fields are stored as ``field[iy, ix]`` over a square grid that covers the circular dish.
Only cells inside the dish mask take part in diffusion.
"""

from __future__ import annotations

import numpy as np

from .config import WorldConfig


class Environment:
    def __init__(self, cfg: WorldConfig, rng: np.random.Generator) -> None:
        self.cfg = cfg
        self.G = G = int(cfg.grid_size)
        self.R = R = float(cfg.dish_radius)
        self.cs = 2.0 * R / G
        centers = (np.arange(G) + 0.5) * self.cs - R
        self.xc, self.yc = np.meshgrid(centers, centers)
        self.mask = np.hypot(self.xc, self.yc) <= R + 0.75 * self.cs
        self.maskf = self.mask.astype(np.float64)
        self.nutrients = np.zeros((G, G), np.float64)
        self.pheromone = np.zeros((G, G), np.float64)
        self.light = np.zeros((G, G), np.float64)
        self.light_gx = np.zeros((G, G), np.float64)
        self.light_gy = np.zeros((G, G), np.float64)
        self.nut_gx = np.zeros((G, G), np.float64)
        self.nut_gy = np.zeros((G, G), np.float64)
        self.day_phase = 0.0
        self.day_factor = 1.0
        self.patch_time = 0.0
        self._last_light_tick: int | None = None
        k = 3
        self.patches = {
            "fx": rng.uniform(0.6, 1.4, k),
            "fy": rng.uniform(0.6, 1.4, k),
            "px": rng.uniform(0, 2 * np.pi, k),
            "py": rng.uniform(0, 2 * np.pi, k),
            "sigma": rng.uniform(0.18, 0.28, k) * R,
            "amp": rng.uniform(0.7, 1.0, k),
        }

    # ------------------------------------------------------------------ indexing
    def index(self, pos: np.ndarray) -> np.ndarray:
        """Flat grid index for world positions (n, 2)."""
        if len(pos) == 0:
            return np.zeros(0, np.int64)
        ix = np.clip(((pos[:, 0] + self.R) / self.cs).astype(np.int64), 0, self.G - 1)
        iy = np.clip(((pos[:, 1] + self.R) / self.cs).astype(np.int64), 0, self.G - 1)
        return iy * self.G + ix

    def nearest_inside(self, flat_idx: np.ndarray) -> np.ndarray:
        """Map indices that fall outside the mask to the nearest masked cell (rare, at the rim)."""
        flat_mask = self.mask.ravel()
        bad = ~flat_mask[flat_idx]
        if bad.any():
            iy, ix = np.divmod(flat_idx[bad], self.G)
            x = self.xc.ravel()[flat_idx[bad]]
            y = self.yc.ravel()[flat_idx[bad]]
            d = np.hypot(x, y)
            s = np.where(d > 0, (self.R - self.cs) / np.maximum(d, 1e-9), 0)
            ix2 = np.clip(((x * s + self.R) / self.cs).astype(np.int64), 0, self.G - 1)
            iy2 = np.clip(((y * s + self.R) / self.cs).astype(np.int64), 0, self.G - 1)
            flat_idx = flat_idx.copy()
            flat_idx[bad] = iy2 * self.G + ix2
        return flat_idx

    # ------------------------------------------------------------------ light
    def spatial_light(self) -> np.ndarray:
        pattern = self.cfg.light_pattern
        if pattern == "uniform":
            return np.ones_like(self.xc)
        if pattern == "gradient":
            return 0.2 + 0.8 * (self.xc / self.R + 1.0) / 2.0
        p = self.patches
        t = self.patch_time
        field = np.full_like(self.xc, 0.28)
        for k in range(len(p["amp"])):
            cx = 0.55 * self.R * np.sin(p["fx"][k] * t * 2 * np.pi + p["px"][k])
            cy = 0.55 * self.R * np.sin(p["fy"][k] * t * 2 * np.pi + p["py"][k])
            d2 = (self.xc - cx) ** 2 + (self.yc - cy) ** 2
            field += p["amp"][k] * np.exp(-d2 / (2.0 * p["sigma"][k] ** 2))
        return np.clip(field, 0.0, 1.0)

    def update_light(self, tick: int) -> None:
        cfg = self.cfg
        elapsed = 1 if self._last_light_tick is None else max(0, tick - self._last_light_tick)
        self._last_light_tick = tick
        self.patch_time += elapsed * cfg.light_patch_speed / max(1, int(cfg.day_length))
        self.compute_light(tick)

    def compute_light(self, tick: int) -> None:
        """Recompute the light field for ``tick`` without advancing the drifting patches."""
        cfg = self.cfg
        day_len = max(1, int(cfg.day_length))
        self.day_phase = (tick % day_len) / day_len  # 0 = midnight, 0.5 = noon
        night = float(np.clip(cfg.night_light, 0.0, 1.0))
        self.day_factor = night + (1.0 - night) * 0.5 * (1.0 - np.cos(2.0 * np.pi * self.day_phase))
        self.light = cfg.light_intensity * self.day_factor * self.spatial_light() * self.maskf
        gy, gx = np.gradient(self.light, self.cs)
        self.light_gx, self.light_gy = gx, gy

    # ------------------------------------------------------------------ transport
    def diffuse(self, field: np.ndarray, coef: float) -> None:
        """Explicit, mass-conserving diffusion restricted to the dish (stable for coef <= 0.25)."""
        if coef <= 0:
            return
        m = self.maskf
        fx = coef * (field[:, 1:] - field[:, :-1]) * m[:, 1:] * m[:, :-1]
        fy = coef * (field[1:, :] - field[:-1, :]) * m[1:, :] * m[:-1, :]
        field[:, :-1] += fx
        field[:, 1:] -= fx
        field[:-1, :] += fy
        field[1:, :] -= fy

    def step(self, tick: int) -> None:
        cfg = self.cfg
        self.diffuse(self.nutrients, min(cfg.nutrient_diffusion, 0.24))
        np.maximum(self.nutrients, 0.0, out=self.nutrients)
        if self.pheromone.any():
            self.diffuse(self.pheromone, min(cfg.pheromone_diffusion, 0.24))
            self.pheromone *= 1.0 - cfg.pheromone_decay
            self.pheromone[self.pheromone < 1e-6] = 0.0
        if tick % 4 == 0:
            gy, gx = np.gradient(self.nutrients, self.cs)
            self.nut_gx, self.nut_gy = gx, gy

    # ------------------------------------------------------------------ bookkeeping
    def add(self, field: np.ndarray, flat_idx: np.ndarray, amount: np.ndarray) -> None:
        if len(flat_idx):
            field.ravel()[:] += np.bincount(flat_idx, weights=amount, minlength=self.G * self.G)

    def add_uniform(self, amount: float) -> None:
        self.nutrients += self.maskf * (amount / self.maskf.sum())

    def take_uniform(self, amount: float) -> float:
        """Remove up to ``amount`` of nutrients proportionally to concentration. Returns what was taken."""
        total = self.nutrients.sum()
        if total <= 0:
            return 0.0
        amount = min(amount, total)
        self.nutrients *= 1.0 - amount / total
        return amount
