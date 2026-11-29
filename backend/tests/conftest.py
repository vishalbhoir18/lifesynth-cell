import pytest

from lifesynth import World, WorldConfig


def small_config(**overrides) -> WorldConfig:
    base = {"seed": 3, "dish_radius": 70.0, "grid_size": 48, "total_biomass": 3000.0, "initial_organisms": 40,
            "initial_algae": 200, "max_organisms": 400, "max_food": 1200}
    return WorldConfig.from_dict({**base, **overrides})


@pytest.fixture
def world() -> World:
    return World(small_config())
