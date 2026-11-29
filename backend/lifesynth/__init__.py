"""Lifesynth Cell: an artificial-life laboratory grounded in biology.

Quick start::

    from lifesynth import World, WorldConfig
    world = World(WorldConfig(seed=1))
    for _ in range(1000):
        world.step()
    print(world.summary())
"""

__version__ = "0.1.0"

from .config import WorldConfig  # noqa: E402
from .world import World  # noqa: E402

__all__ = ["World", "WorldConfig", "__version__"]
