"""The virtual cell must reproduce textbook genotype -> phenotype relationships."""

import numpy as np
import pytest
from conftest import small_config

from lifesynth import World, api, vcell


def _sim(edits=None, perturbation="none", **kw):
    return vcell.simulate(edits, None, perturbation, duration=kw.get("duration", 200), at=kw.get("at", 30))


def test_genetic_code():
    assert vcell.GENETIC_CODE["ATG"] == "M"
    assert {vcell.GENETIC_CODE[c] for c in ("TAA", "TAG", "TGA")} == {"*"}
    assert vcell.GENETIC_CODE["TGG"] == "W"
    assert len(vcell.GENETIC_CODE) == 64
    assert vcell.translate("ATGGCTTAAGGG") == "MA"


def test_wild_type_is_a_plausible_cell():
    wt, _ = vcell.parse_edits(None)
    y = vcell.steady_state(wt, vcell.DEFAULT_ENV)
    o = vcell.observe(wt, vcell.DEFAULT_ENV, y)
    ph = o["phenome"]
    assert 20 < ph["doubling_time"] < 120  # minutes
    assert 0.6 < ph["energy_charge"] < 0.98
    assert 0.12 < ph["ribosome_fraction"] < 0.3
    assert abs(sum(o["proteome_fraction"].values()) - 1.0) < 1e-6
    d = vcell.Model(wt, vcell.DEFAULT_ENV).evaluate(y)["d"]
    assert np.abs(d).max() < 1e-4  # a true steady state


def test_mutation_classes():
    gene = "sodA"
    wt = vcell.WT_SEQUENCES[gene]
    silent = vcell.analyse_sequence(gene, vcell._point_mutation(gene, "synonymous"))
    assert silent["events"][0]["type"] == "synonymous" and silent["activity"] == 1.0
    stop = vcell.analyse_sequence(gene, vcell._point_mutation(gene, "nonsense"))
    assert stop["events"][0]["type"] == "nonsense" and stop["activity"] == 0.0
    shift = vcell.analyse_sequence(gene, wt[:30] + wt[31:])
    assert shift["events"][0]["type"] == "frameshift" and shift["activity"] == 0.0
    start = vcell.analyse_sequence(gene, "ATC" + wt[3:])
    assert not start["expressed"]
    with pytest.raises(ValueError):
        vcell.analyse_sequence(gene, "ATGXYZ")


def test_knockout_of_essential_gene_is_lethal():
    r = _sim({"genes": {"rpsL": {"knockout": True}}})
    assert r["mutant"]["before"]["phenome"]["growth_rate"] < 1e-3
    assert not r["ecology"]["viable"]


def test_sod_knockout_suffers_in_bright_light():
    r = _sim({"genes": {"sodA": {"knockout": True}}}, "high_light")
    ros_wt = max(r["wild_type"]["series"]["metabolite:ROS"])
    ros_mut = max(r["mutant"]["series"]["metabolite:ROS"])
    assert ros_mut > 5 * ros_wt
    assert r["mutant"]["after"]["phenome"]["growth_rate"] < 0.5 * r["wild_type"]["after"]["phenome"]["growth_rate"]
    assert r["ecology"]["multipliers"]["stress"] > 5


def test_overexpression_burden_and_transcriptome_proteome_discordance():
    burden = _sim({"genes": {"fliC": {"promoter": 8}}})
    assert burden["log2fc"]["proteome"]["fliC"] > 2
    assert burden["ecology"]["multipliers"]["growth"] < 0.97  # ribosomes are shared
    # A nonsense allele: mRNA up (the starving cell keeps inducing it), protein function gone.
    seq = vcell._point_mutation("amtB", "nonsense")
    r = _sim({"genes": {"amtB": {"sequence": seq}}}, "starvation")
    assert r["log2fc"]["transcriptome"]["amtB"] > 0
    assert r["log2fc"]["fluxes"]["uptake"] < -3


def test_stringent_response_matters_only_under_starvation():
    r = _sim({"genes": {"relA": {"knockout": True}}}, "starvation")
    wt, mut = r["wild_type"], r["mutant"]
    assert mut["before"]["phenome"]["growth_rate"] > 0.85 * wt["before"]["phenome"]["growth_rate"]
    assert min(mut["series"]["metabolite:AA"]) < min(wt["series"]["metabolite:AA"])


def test_cis_regulatory_site_deletion():
    r = _sim({"genes": {"sodA": {"remove_sites": ["oxyR"]}}}, "high_light")
    assert max(r["mutant"]["series"]["protein:sodA"]) < max(r["wild_type"]["series"]["protein:sodA"])
    with pytest.raises(ValueError):
        vcell.parse_edits({"genes": {"sodA": {"remove_sites": ["litR"]}}})


def test_every_preset_runs():
    for p in vcell.presets():
        r = vcell.simulate(p["edits"], None, p["perturbation"], duration=120, at=20)
        assert r["t"] and "multipliers" in r["ecology"]


def test_wild_type_multipliers_are_neutral():
    assert all(v == 1.0 for v in vcell.ecology(None)["multipliers"].values())


def test_release_into_the_dish_conserves_matter_and_is_inherited():
    w = World(small_config())
    before = w.total_biomass()
    out = api.release_strain(w, {"edits": {"genes": {"fliC": {"promoter": 6}}}, "archetype": "luca", "count": 5})
    assert out["strain"] in w.strains and out["control"] in w.strains
    assert w.total_biomass() == pytest.approx(before, rel=1e-9)
    assert (w.orgs.strain == out["strain"]).sum() == 5
    assert (w.orgs.strain == out["control"]).sum() == 5
    eng = w.orgs.vmult[w.orgs.strain == out["strain"]]
    assert np.all(eng[:, 2] > 1.5)  # motility multiplier
    w.step(800)
    assert w.total_biomass() == pytest.approx(w.expected_biomass, rel=1e-8)
    counts = {s["id"]: s["count"] for s in api.strains(w)}
    assert set(counts) == {out["strain"], out["control"]}
    assert "strains" in w.history[-1]
