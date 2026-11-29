import numpy as np

from lifesynth import brain
from lifesynth.genome import (
    MAX_CELLS,
    TRAITS,
    Genomes,
    decode_traits,
    encode_trait,
    genetic_distance,
    layout,
    mutate,
    recombine,
)
from lifesynth.presets import ARCHETYPES


def _batch(n=64):
    return Genomes.concat([ARCHETYPES["hunter"].genome()] * (n // 2) + [ARCHETYPES["volvocella"].genome()] * (n // 2))


def test_trait_encoding_round_trip():
    for t in TRAITS:
        for value in (t.lo, (t.lo + t.hi) / 2, t.hi):
            g = np.array([[encode_trait(t.name, value) if s.name == t.name else 0.5 for s in TRAITS]], np.float32)
            assert np.isclose(decode_traits(g)[t.name][0], value, rtol=1e-4)


def test_mutation_keeps_genomes_valid():
    rng = np.random.default_rng(0)
    g = _batch()
    for _ in range(50):
        g = mutate(rng, g, scale=3.0)
    assert np.all((g.traits >= 0) & (g.traits <= 1))
    assert np.all(np.abs(g.brain) <= 4.0)
    assert np.all((g.bp_len >= 1) & (g.bp_len <= MAX_CELLS))
    for i in range(len(g)):
        n = int(g.bp_len[i])
        assert np.all(g.bp_parent[i, 1:n] < np.arange(1, n))
        assert np.all((g.bp_type[i, :n] >= 0) & (g.bp_type[i, :n] < 7))
        hexes = layout(g.bp_type[i], g.bp_parent[i], g.bp_dir[i], n)
        assert len({tuple(h) for h in hexes.tolist()}) == n  # no two cells in one place


def test_mutation_is_heritable_variation_not_noise():
    rng = np.random.default_rng(1)
    parent = _batch(2)
    child = mutate(rng, parent, scale=1.0)
    assert np.all(genetic_distance(parent, child) < 0.2)


def test_recombination_mixes_parents():
    rng = np.random.default_rng(2)
    a = Genomes.concat([ARCHETYPES["hunter"].genome()] * 200)
    b = Genomes.concat([ARCHETYPES["grazer"].genome()] * 200)
    kids = recombine(rng, a, b)
    from_a = np.isclose(kids.traits, a.traits).mean()
    assert 0.3 < from_a < 0.9
    plans_from_a = (kids.bp_len == a.bp_len).mean()
    assert 0.3 < plans_from_a < 0.7
    assert kids.brain.shape == (200, brain.W_SIZE)


def test_distance_is_zero_for_clones_and_symmetric():
    a = _batch(4)
    b = a.take(np.arange(3, -1, -1))
    assert np.allclose(genetic_distance(a, a), 0)
    assert np.allclose(genetic_distance(a, b), genetic_distance(b, a))


def test_brain_forward_shapes_and_bounds():
    rng = np.random.default_rng(3)
    w = brain.random_brains(rng, 10)
    x = rng.normal(size=(10, brain.N_IN)).astype(np.float32)
    h, out = brain.forward(w, x, np.zeros((10, brain.N_HID), np.float32))
    assert h.shape == (10, brain.N_HID) and out.shape == (10, brain.N_OUT)
    assert np.all(np.abs(out) <= 1)


def test_luca_steers_towards_food():
    g = ARCHETYPES["luca"].genome()
    x = np.zeros((2, brain.N_IN), np.float32)
    x[:, brain.IDX["bias"]] = 1
    x[0, brain.IDX["plant_sin"]] = 1.0  # food on the left
    x[1, brain.IDX["plant_sin"]] = -1.0  # food on the right
    _, out = brain.forward(np.repeat(g.brain, 2, axis=0), x, np.zeros((2, brain.N_HID), np.float32))
    turn = out[:, brain.OUT["turn"]]
    assert turn[0] > 0.3 and turn[1] < -0.3
    assert np.all(out[:, brain.OUT["thrust"]] > 0.2)
