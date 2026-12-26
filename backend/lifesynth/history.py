"""Bounded snapshot history for rewinding and forking a live run.

Snapshots use the pickle free save and load format from World, so a
restore reproduces the saved tick exactly, including generator state.
A fork restores that state and then replaces the generator seed, so the
new branch diverges from an identical starting point.
"""

from __future__ import annotations

import base64
import io
import json
from dataclasses import dataclass

import numpy as np

from .world import World

HISTORY_INTERVAL = 120
HISTORY_MAX_SNAPSHOTS = 90
EXPORT_FORMAT = "lifesynth-history"
EXPORT_VERSION = 1


@dataclass(frozen=True)
class Snapshot:
    tick: int
    data: bytes
    population: int
    biomass: float

    def info(self) -> dict:
        return {
            "tick": self.tick,
            "population": self.population,
            "biomass": round(self.biomass, 6),
        }


class RunHistory:
    """A small ring of whole world snapshots, oldest first."""

    def __init__(
        self,
        interval: int = HISTORY_INTERVAL,
        max_snapshots: int = HISTORY_MAX_SNAPSHOTS,
    ) -> None:
        if interval <= 0:
            raise ValueError("history interval must be positive")
        if max_snapshots <= 0:
            raise ValueError("history size must be positive")
        self.interval = int(interval)
        self.max_snapshots = int(max_snapshots)
        self.snapshots: list[Snapshot] = []

    def reset(self, world: World) -> None:
        self.snapshots.clear()
        self.record(world, force=True)

    def record(self, world: World, force: bool = False) -> bool:
        tick = int(world.tick)
        if not force and tick % self.interval:
            return False
        if self.snapshots and self.snapshots[-1].tick == tick and not force:
            return False
        buffer = io.BytesIO()
        world.save(buffer)
        snapshot = Snapshot(
            tick=tick,
            data=buffer.getvalue(),
            population=len(world.orgs),
            biomass=float(world.total_biomass()),
        )
        if self.snapshots and self.snapshots[-1].tick == tick:
            self.snapshots[-1] = snapshot
        else:
            self.snapshots.append(snapshot)
        excess = len(self.snapshots) - self.max_snapshots
        if excess > 0:
            del self.snapshots[:excess]
        return True

    def info(self, world: World | None = None) -> dict:
        ticks = [snapshot.tick for snapshot in self.snapshots]
        return {
            "interval": self.interval,
            "max_snapshots": self.max_snapshots,
            "snapshots": [snapshot.info() for snapshot in self.snapshots],
            "earliest_tick": ticks[0] if ticks else None,
            "latest_tick": ticks[-1] if ticks else None,
            "current_tick": int(world.tick) if world is not None else None,
        }

    def _snapshot_at(self, tick: int) -> Snapshot:
        if not self.snapshots:
            raise ValueError("no snapshots have been recorded yet")
        tick = int(tick)
        candidates = [item for item in self.snapshots if item.tick <= tick]
        if not candidates:
            raise ValueError(
                f"tick {tick} is before the earliest snapshot "
                f"at tick {self.snapshots[0].tick}"
            )
        return candidates[-1]

    def _restore(self, tick: int) -> World:
        snapshot = self._snapshot_at(tick)
        world = World.load(io.BytesIO(snapshot.data))
        self.snapshots = [
            item for item in self.snapshots if item.tick <= snapshot.tick
        ]
        return world

    def rewind(self, tick: int) -> World:
        """Restore the snapshot at or before tick and drop the old future."""
        return self._restore(tick)

    def fork(self, tick: int, seed: int | None = None) -> World:
        """Restore a snapshot, then continue it under a different seed."""
        world = self._restore(tick)
        if seed is None:
            seed = (int(world.cfg.seed) + 1_000_003 * (world.tick + 1)) % (2**32)
        seed = int(seed) % (2**32)
        world.cfg.seed = seed
        world.rng = np.random.default_rng(seed)
        if hasattr(world.env, "rng"):
            world.env.rng = world.rng
        self.record(world, force=True)
        return world

    def export(self) -> dict:
        """Return the recorded history as JSON ready data."""
        return {
            "format": EXPORT_FORMAT,
            "version": EXPORT_VERSION,
            "interval": self.interval,
            "max_snapshots": self.max_snapshots,
            "snapshots": [
                {
                    **snapshot.info(),
                    "data": base64.b64encode(snapshot.data).decode("ascii"),
                }
                for snapshot in self.snapshots
            ],
        }

    def export_json(self) -> str:
        return json.dumps(self.export(), separators=(",", ":"))
