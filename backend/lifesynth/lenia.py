"""The CA lab: Lenia and Conway's Game of Life.

Cellular automata are the minimal end of artificial life. There is no genome and no
metabolism, only a local update rule. Patterns still emerge that move, persist and
replicate.

* **Game of Life** (Conway 1970, popularised by Gardner): binary states,
  B3/S23 rule.
* **Lenia** (Chan 2019, *Complex Systems* 28(3)): continuous states, space and time.
  The state ``A`` is convolved with a smooth ring kernel ``K`` and pushed through a
  Gaussian growth function ``G``::

      A[t+dt] = clip(A[t] + dt * G(K * A[t]), 0, 1)
      G(u) = 2 * exp(-(u - mu)^2 / (2 sigma^2)) - 1

  With the right ``(mu, sigma)``, solitons such as *Orbium* glide like microorganisms.
"""

from __future__ import annotations

import re

import numpy as np

# Orbium unicaudatus (Chan 2019), R=13, T=10, mu=0.15, sigma=0.015.
ORBIUM = np.array([
    [0, 0, 0, 0, 0, 0, 0.1, 0.14, 0.1, 0, 0, 0.03, 0.03, 0, 0, 0.3, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0.08, 0.24, 0.3, 0.3, 0.18, 0.14, 0.15, 0.16, 0.15, 0.09, 0.2, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0.15, 0.34, 0.44, 0.46, 0.38, 0.18, 0.14, 0.11, 0.13, 0.19, 0.18, 0.45, 0, 0, 0],
    [0, 0, 0, 0, 0.06, 0.13, 0.39, 0.5, 0.5, 0.37, 0.06, 0, 0, 0, 0.02, 0.16, 0.68, 0, 0, 0],
    [0, 0, 0, 0.11, 0.17, 0.17, 0.33, 0.4, 0.38, 0.28, 0.14, 0, 0, 0, 0, 0, 0.18, 0.42, 0, 0],
    [0, 0, 0.09, 0.18, 0.13, 0.06, 0.08, 0.26, 0.32, 0.32, 0.27, 0, 0, 0, 0, 0, 0, 0.82, 0, 0],
    [0.27, 0, 0.16, 0.12, 0, 0, 0, 0.25, 0.38, 0.44, 0.45, 0.34, 0, 0, 0, 0, 0, 0.22, 0.17, 0],
    [0, 0.07, 0.2, 0.02, 0, 0, 0, 0.31, 0.48, 0.57, 0.6, 0.57, 0, 0, 0, 0, 0, 0, 0.49, 0],
    [0, 0.59, 0.19, 0, 0, 0, 0, 0.2, 0.57, 0.69, 0.76, 0.76, 0.49, 0, 0, 0, 0, 0, 0.36, 0],
    [0, 0.58, 0.19, 0, 0, 0, 0, 0, 0.67, 0.83, 0.9, 0.92, 0.87, 0.12, 0, 0, 0, 0, 0.22, 0.07],
    [0, 0, 0.46, 0, 0, 0, 0, 0, 0.7, 0.93, 1, 1, 1, 0.61, 0, 0, 0, 0, 0.18, 0.11],
    [0, 0, 0.82, 0, 0, 0, 0, 0, 0.47, 1, 1, 0.98, 1, 0.96, 0.27, 0, 0, 0, 0.19, 0.1],
    [0, 0, 0.46, 0, 0, 0, 0, 0, 0.25, 1, 1, 0.84, 0.92, 0.97, 0.54, 0.14, 0.04, 0.1, 0.21, 0.05],
    [0, 0, 0, 0.4, 0, 0, 0, 0, 0.09, 0.8, 1, 0.82, 0.8, 0.85, 0.63, 0.31, 0.18, 0.19, 0.2, 0.01],
    [0, 0, 0, 0.36, 0.1, 0, 0, 0, 0.05, 0.54, 0.86, 0.79, 0.74, 0.72, 0.6, 0.39, 0.28, 0.24, 0.13, 0],
    [0, 0, 0, 0.01, 0.3, 0.07, 0, 0, 0.08, 0.36, 0.64, 0.7, 0.64, 0.6, 0.51, 0.39, 0.29, 0.19, 0.04, 0],
    [0, 0, 0, 0, 0.1, 0.24, 0.14, 0.1, 0.15, 0.29, 0.45, 0.53, 0.52, 0.46, 0.4, 0.31, 0.21, 0.08, 0, 0],
    [0, 0, 0, 0, 0, 0.08, 0.21, 0.21, 0.22, 0.29, 0.36, 0.39, 0.37, 0.33, 0.26, 0.18, 0.09, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0.03, 0.13, 0.19, 0.22, 0.24, 0.24, 0.23, 0.18, 0.13, 0.05, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0.02, 0.06, 0.08, 0.09, 0.07, 0.05, 0.01, 0, 0, 0, 0, 0],
], dtype=np.float64)

# Classic Life patterns in run-length encoding (RLE).
LIFE_PATTERNS: dict[str, str] = {
    "glider": "bob$2bo$3o!",
    "lwss": "bo2bo$o4b$o3bo$4o!",
    "r_pentomino": "b2o$2ob$bo!",
    "acorn": "bo5b$3bo3b$2o2b3o!",
    "pulsar": (
        "2b3o3b3o2b2$o4bobo4bo$o4bobo4bo$o4bobo4bo$2b3o3b3o2b2$2b3o3b3o2b$o4bobo4bo$"
        "o4bobo4bo$o4bobo4bo2$2b3o3b3o!"
    ),
    "gosper_gun": (
        "24bo11b$22bobo11b$12b2o6b2o12b2o$11bo3bo4b2o12b2o$2o8bo5bo3b2o14b$"
        "2o8bo3bob2o4bobo11b$10bo5bo7bo11b$11bo3bo20b$12b2o!"
    ),
}


def parse_rle(rle: str) -> np.ndarray:
    """Decode a run-length-encoded Life pattern into a 0/1 array."""
    rows: list[list[int]] = [[]]
    for count, tag in re.findall(r"(\d*)([bo$!])", rle):
        n = int(count) if count else 1
        if tag == "b":
            rows[-1].extend([0] * n)
        elif tag == "o":
            rows[-1].extend([1] * n)
        elif tag == "$":
            rows.extend([] for _ in range(n))
        elif tag == "!":
            break
    width = max(len(r) for r in rows)
    return np.array([r + [0] * (width - len(r)) for r in rows], dtype=np.uint8)


class Lenia:
    def __init__(self, size: int = 128, R: float = 13, T: float = 10, mu: float = 0.15, sigma: float = 0.015,
                 beta: tuple[float, ...] = (1.0,)) -> None:
        self.size = int(size)
        self.R, self.T, self.mu, self.sigma, self.beta = float(R), float(T), float(mu), float(sigma), tuple(beta)
        self.A = np.zeros((self.size, self.size), np.float64)
        self.generation = 0
        self._build_kernel()

    def _build_kernel(self) -> None:
        n = self.size
        mid = n // 2
        y, x = np.ogrid[-mid : n - mid, -mid : n - mid]
        D = np.sqrt(x * x + y * y) / self.R
        B = len(self.beta)
        Dr = D * B
        ring = np.minimum(Dr.astype(int), B - 1)
        frac = Dr % 1.0
        with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
            bump = np.where((frac > 0) & (frac < 1), np.exp(4.0 - 1.0 / (frac * (1.0 - frac))), 0.0)
        K = (D < 1) * np.array(self.beta)[ring] * bump
        K = K / K.sum()
        self.kernel = K
        self.fK = np.fft.fft2(np.fft.fftshift(K))

    def growth(self, U: np.ndarray) -> np.ndarray:
        return 2.0 * np.exp(-((U - self.mu) ** 2) / (2.0 * self.sigma**2)) - 1.0

    def step(self, n: int = 1) -> None:
        for _ in range(n):
            U = np.real(np.fft.ifft2(np.fft.fft2(self.A) * self.fK))
            self.A = np.clip(self.A + self.growth(U) / self.T, 0.0, 1.0)
            self.generation += 1

    def place(self, pattern: np.ndarray, cx: int, cy: int, rotate: int = 0) -> None:
        p = np.rot90(pattern, rotate)
        h, w = p.shape
        ys = (np.arange(h) + cy - h // 2) % self.size
        xs = (np.arange(w) + cx - w // 2) % self.size
        self.A[np.ix_(ys, xs)] = np.maximum(self.A[np.ix_(ys, xs)], p)

    def mass(self) -> float:
        return float(self.A.sum())


class Life:
    def __init__(self, size: int = 128) -> None:
        self.size = int(size)
        self.A = np.zeros((self.size, self.size), np.uint8)
        self.generation = 0

    def step(self, n: int = 1) -> None:
        for _ in range(n):
            A = self.A
            neighbours = sum(
                np.roll(np.roll(A, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dx, dy) != (0, 0)
            )
            self.A = ((neighbours == 3) | ((A == 1) & (neighbours == 2))).astype(np.uint8)
            self.generation += 1

    def place(self, pattern: np.ndarray, cx: int, cy: int, rotate: int = 0) -> None:
        p = np.rot90(pattern, rotate)
        h, w = p.shape
        ys = (np.arange(h) + cy - h // 2) % self.size
        xs = (np.arange(w) + cx - w // 2) % self.size
        self.A[np.ix_(ys, xs)] |= p.astype(np.uint8)

    def population(self) -> int:
        return int(self.A.sum())


LAB_PRESETS = {
    "lenia": ["orbium", "orbium_swarm", "soup"],
    "life": ["gosper_gun", "glider_fleet", "r_pentomino", "acorn", "pulsar", "soup"],
}


class Lab:
    """A self-contained CA experiment, streamed to the browser by the server or the Pyodide worker."""

    def __init__(self, mode: str = "lenia", preset: str | None = None, size: int = 128, seed: int = 0,
                 params: dict | None = None) -> None:
        if mode not in LAB_PRESETS:
            raise ValueError(f"unknown lab mode '{mode}'")
        self.mode = mode
        self.size = int(np.clip(size, 32, 512))
        self.rng = np.random.default_rng(seed)
        self.params = {"R": 13.0, "T": 10.0, "mu": 0.15, "sigma": 0.015, **(params or {})}
        self.reset(preset or LAB_PRESETS[mode][0])

    def reset(self, preset: str) -> None:
        if preset not in LAB_PRESETS[self.mode]:
            raise ValueError(f"unknown preset '{preset}' for {self.mode}")
        self.preset = preset
        n, rng = self.size, self.rng
        if self.mode == "lenia":
            p = self.params
            self.ca = Lenia(n, R=p["R"], T=p["T"], mu=p["mu"], sigma=p["sigma"])
            if preset == "orbium":
                self.ca.place(ORBIUM, n // 2, n // 2)
            elif preset == "orbium_swarm":
                for _ in range(max(2, n // 40)):
                    self.ca.place(ORBIUM, int(rng.integers(n)), int(rng.integers(n)), int(rng.integers(4)))
            else:  # primordial soup: random noise patches about two kernel radii wide
                for _ in range(max(4, (n * n) // 1600)):
                    w = int(rng.integers(24, 38))
                    patch = rng.random((w, w)) * (rng.random((w, w)) < 0.55)
                    self.ca.place(patch, int(rng.integers(n)), int(rng.integers(n)))
        else:
            self.ca = Life(n)
            if preset == "glider_fleet":
                g = parse_rle(LIFE_PATTERNS["glider"])
                for _ in range(max(6, n // 8)):
                    self.ca.place(g, int(rng.integers(n)), int(rng.integers(n)), int(rng.integers(4)))
            elif preset == "soup":
                self.ca.A = (rng.random((n, n)) < 0.3).astype(np.uint8)
            else:
                pat = parse_rle(LIFE_PATTERNS[preset])
                cx = n // 4 if preset == "gosper_gun" else n // 2
                cy = n // 4 if preset == "gosper_gun" else n // 2
                self.ca.place(pat, cx, cy)

    def set_params(self, params: dict) -> None:
        if self.mode != "lenia":
            return
        for k in ("R", "T", "mu", "sigma"):
            if k in params:
                self.params[k] = float(params[k])
        A = self.ca.A
        self.ca = Lenia(self.size, R=self.params["R"], T=self.params["T"], mu=self.params["mu"],
                        sigma=self.params["sigma"])
        self.ca.A = A

    def stamp(self, x: float, y: float, kind: str = "auto") -> None:
        """Drop a pattern at normalised coordinates (0..1)."""
        cx, cy = int(x * self.size) % self.size, int(y * self.size) % self.size
        rot = int(self.rng.integers(4))
        if self.mode == "lenia":
            if kind == "noise":
                w = 16
                self.ca.place(self.rng.random((w, w)) * 0.8, cx, cy)
            else:
                self.ca.place(ORBIUM, cx, cy, rot)
        else:
            name = kind if kind in LIFE_PATTERNS else "glider"
            self.ca.place(parse_rle(LIFE_PATTERNS[name]), cx, cy, rot)

    def step(self, n: int = 1) -> None:
        self.ca.step(n)

    def grid_u8(self) -> np.ndarray:
        if self.mode == "lenia":
            return (np.clip(self.ca.A, 0, 1) * 255).astype(np.uint8)
        return (self.ca.A * 255).astype(np.uint8)

    def header(self) -> dict:
        return {
            "type": "lab",
            "mode": self.mode,
            "preset": self.preset,
            "size": self.size,
            "generation": self.ca.generation,
            "mass": float(self.ca.A.sum()),
            "params": self.params if self.mode == "lenia" else {},
        }

    @staticmethod
    def describe() -> dict:
        return {"modes": LAB_PRESETS, "life_patterns": list(LIFE_PATTERNS)}
