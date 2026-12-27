"""Cell-type colours: colour-blind-safe and never the only cue (issue #12)."""

from lifesynth.celltypes import CELL_TYPES

# Okabe-Ito palette (Wong 2011), minus black, which vanishes on the dark dish.
OKABE_ITO = {"#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7"}


def test_cell_type_colours_are_okabe_ito_and_distinct():
    colours = [c.color for c in CELL_TYPES]
    assert len(set(colours)) == len(colours)
    assert set(colours) == OKABE_ITO


def test_photocyte_and_flagellocyte_no_longer_look_alike():
    by_key = {c.key: c.color for c in CELL_TYPES}
    # The pair named in #12: green vs teal became bluish green vs sky blue.
    assert by_key["photocyte"] == "#009E73"
    assert by_key["flagellocyte"] == "#56B4E9"
