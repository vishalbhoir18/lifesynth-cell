import io

import numpy as np
import pytest
from conftest import small_config

from lifesynth import World
from lifesynth.presets import WORLD_PRESETS


def test_biomass_is_conserved(world):
    """Matter is neither created nor destroyed: it only cycles between pools."""
    start = world.total_biomass()
    assert start == pytest.approx(world.expected_biomass, rel=1e-9)
    world.step(600)
    assert world.total_biomass() == pytest.approx(world.expected_biomass, rel=1e-8)
    assert np.all(world.env.nutrients >= -1e-9)
    assert np.all(world.orgs.energy >= -1e-9)
    assert np.all(world.food.energy >= 0)


@pytest.mark.parametrize("preset", list(WORLD_PRESETS))
def test_every_preset_runs(preset):
    w = World(small_config(preset=preset))
    w.step(300)
    assert w.total_biomass() == pytest.approx(w.expected_biomass, rel=1e-8)
    assert len(w.history) > 0


def test_life_reproduces_develops_and_dies(world):
    world.step(2500)
    totals = {k: world.totals[k] + world.counters[k] for k in world.totals}
    assert totals["births"] > 0, "nobody reproduced"
    assert totals["deaths"] > 0, "nobody died"
    assert world.orgs.generation.max() >= 1
    # Development never exceeds the body plan and cells never overlap within a body.
    O = world.orgs
    assert np.all(O.n_cells <= O.bp_len)
    for i in range(len(O)):
        hexes = {tuple(h) for h in O.cell_hex[i, : O.n_cells[i]].tolist()}
        assert len(hexes) == O.n_cells[i]


def test_organisms_stay_in_the_dish(world):
    world.step(400)
    oi, ci, cpos, _ = world.cell_positions()
    assert np.all(np.hypot(cpos[:, 0], cpos[:, 1]) <= world.cfg.dish_radius + 2.0)


def test_same_seed_same_history():
    a, b = World(small_config()), World(small_config())
    a.step(300)
    b.step(300)
    assert np.array_equal(a.orgs.id, b.orgs.id)
    assert np.allclose(a.orgs.pos, b.orgs.pos)


def test_snapshot_round_trip_continues_identically(world):
    world.step(200)
    buf = io.BytesIO()
    world.save(buf)
    buf.seek(0)
    clone = World.load(buf)
    assert clone.tick == world.tick
    assert clone.total_biomass() == pytest.approx(world.total_biomass(), rel=1e-12)
    world.step(150)
    clone.step(150)
    assert np.array_equal(world.orgs.id, clone.orgs.id)
    assert np.allclose(world.orgs.pos, clone.orgs.pos)
    assert np.allclose(world.env.nutrients, clone.env.nutrients)


def test_snapshot_rejects_garbage():
    with pytest.raises((ValueError, OSError)):
        World.load(io.BytesIO(b"definitely not a snapshot"))


def test_extinction_triggers_abiogenesis():
    w = World(small_config(initial_organisms=0))
    assert len(w.orgs) == 0
    w.step(60)
    assert len(w.orgs) > 0
    assert any(e["kind"] == "abiogenesis" for e in w.events)


def test_temperature_raises_metabolic_cost():
    """Q10: the same organisms burn energy faster when it is warmer."""
    losses = []
    for temperature in (10.0, 30.0):
        w = World(small_config(initial_algae=0, temperature=temperature, algae_seed_rate=0.0,
                               photosynthesis_rate=0.0))
        e0 = w.orgs.energy.sum()
        w.step(50)
        losses.append(e0 - w.orgs.energy.sum())
    assert losses[1] > losses[0] * 1.5
