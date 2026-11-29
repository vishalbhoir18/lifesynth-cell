import numpy as np

from lifesynth.lenia import LIFE_PATTERNS, Lab, parse_rle


def _torus_com(A):
    n = A.shape[0]
    ang = 2 * np.pi * np.arange(n) / n

    def axis(profile):
        return (np.arctan2((profile * np.sin(ang)).sum(), (profile * np.cos(ang)).sum()) * n / (2 * np.pi)) % n

    return np.array([axis(A.sum(0)), axis(A.sum(1))])


def test_orbium_is_a_glider():
    lab = Lab("lenia", "orbium", size=96)
    c0 = _torus_com(lab.ca.A)
    lab.step(300)
    mass = lab.ca.mass()
    assert 55 < mass < 90, f"Orbium should keep its mass (~71), got {mass:.1f}"
    d = np.abs(_torus_com(lab.ca.A) - c0)
    d = np.minimum(d, 96 - d)
    assert np.hypot(*d) > 8, "Orbium should move"


def test_gosper_gun_emits_a_glider_every_30_generations():
    lab = Lab("life", "gosper_gun", size=128)
    pops = [lab.ca.population()]
    for _ in range(3):
        lab.step(30)
        pops.append(lab.ca.population())
    assert np.diff(pops).tolist() == [5, 5, 5]


def test_rle_parser():
    glider = parse_rle(LIFE_PATTERNS["glider"])
    assert glider.shape == (3, 3) and glider.sum() == 5


def test_lab_frame_grid():
    lab = Lab("life", "soup", size=64, seed=1)
    lab.step(5)
    g = lab.grid_u8()
    assert g.shape == (64, 64) and g.dtype == np.uint8
