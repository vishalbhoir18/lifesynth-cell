"""The virtual cell: an interactive systems-biology model.

    GENOME --transcription--> TRANSCRIPTOME --translation--> PROTEOME --catalysis--> METABOLOME
       ^                                                                               |
       +----------------- regulation (transcription factors sense metabolites) ---------+
                                                    |
                                                    v
                                PHENOME (growth, energy, stress, motility) --> ECOLOGY (fitness in the dish)

A coarse-grained "whole-cell" model of a photosynthetic, phagotrophic protist with
16 genes plus a lumped housekeeping sector. It follows the resource-allocation tradition
of Scott et al. 2010 (Science, bacterial growth laws), Weiße et al. 2015 (PNAS, mechanistic
links between gene expression and growth) and the whole-cell idea of Karr et al. 2012 (Cell).

* **Genome**: each gene has a promoter (transcription rate and the transcription-factor
  binding sites it carries), a ribosome-binding strength, and an abridged coding sequence
  that is translated with the standard genetic code. A point mutation can be silent,
  missense, nonsense, start-loss or frameshift, and its effect on protein activity and
  stability depends on where it lands: active site, buried core or surface.
* **Transcriptome**: ``dm/dt = α·promoter·Π(regulation)·energy − (δm + μ)·m``
* **Proteome**: ribosomes, themselves made by the cell, are shared between all mRNAs
  (proteome allocation). Over-expressing one gene starves the others, which is the
  "burden" of gene expression. Proteins degrade, faster when oxidised by ROS, and are
  diluted by growth.
* **Metabolome**: Michaelis–Menten reactions catalysed by the proteins: light harvesting,
  carbon fixation, respiration (ATP), nutrient uptake, amino-acid synthesis, lipid storage
  and mobilisation, digestion of engulfed food, ROS detoxification, motility.
* **Regulation**: five transcription factors sense the metabolome. They are modelled on the
  stringent response (RelA/ppGpp), catabolite control (CRP–cAMP), nitrogen control (NtrC),
  the oxidative-stress response (OxyR) and light signalling (LitR). The motifs include
  negative autoregulation (Rosenfeld et al. 2002) and single-input modules (Alon 2007).
* **Phenome**: growth rate μ emerges from ribosome flux. Energy charge, ROS, lipid stores
  and motility are read off the state.

Every function is pure (no global state), so the server and the in-browser (Pyodide)
engine can call it freely.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.integrate import solve_ivp

# =============================================================================== genetic code
_BASES = "TCAG"
_AA_TABLE = "FFLLSSSSYY**CC*WLLLLPPPPHHQQRRRRIIIMTTTTNNKKSSRRVVVVAAAADDEEGGGG"
GENETIC_CODE: dict[str, str] = {
    a + b + c: _AA_TABLE[16 * i + 4 * j + k]
    for i, a in enumerate(_BASES)
    for j, b in enumerate(_BASES)
    for k, c in enumerate(_BASES)
}
THREE_LETTER = {
    "A": "Ala", "R": "Arg", "N": "Asn", "D": "Asp", "C": "Cys", "Q": "Gln", "E": "Glu", "G": "Gly", "H": "His",
    "I": "Ile", "L": "Leu", "K": "Lys", "M": "Met", "F": "Phe", "P": "Pro", "S": "Ser", "T": "Thr", "W": "Trp",
    "Y": "Tyr", "V": "Val", "*": "Ter",
}
AA_CLASS = {**dict.fromkeys("AVLIMFW", "hydrophobic"), **dict.fromkeys("STNQYC", "polar"),
            **dict.fromkeys("KRH", "positive"), **dict.fromkeys("DE", "negative"), **dict.fromkeys("GP", "special")}
_AA_FREQ = {"L": 9.9, "A": 8.3, "G": 7.1, "V": 6.9, "E": 6.8, "S": 6.6, "I": 5.9, "K": 5.8, "R": 5.5, "D": 5.5,
            "T": 5.3, "P": 4.7, "N": 4.1, "Q": 3.9, "F": 3.9, "Y": 2.9, "M": 2.4, "H": 2.3, "C": 1.4, "W": 1.1}
_CATALYTIC = "HDSCKERY"
_SYNONYMS: dict[str, list[str]] = {}
for _codon, _aa in GENETIC_CODE.items():
    _SYNONYMS.setdefault(_aa, []).append(_codon)


def translate(dna: str) -> str:
    """Translate a coding sequence until the first stop codon (the stop is not included)."""
    out = []
    for i in range(0, len(dna) - 2, 3):
        aa = GENETIC_CODE.get(dna[i : i + 3], "X")
        if aa == "*":
            break
        out.append(aa)
    return "".join(out)


# =============================================================================== genes
@dataclass(frozen=True)
class Gene:
    key: str
    module: str
    product: str
    analog: str
    role: str
    alpha: float  # maximal transcription rate (mRNA per min)
    dp: float  # protein degradation rate (per min)


GENES: list[Gene] = [
    Gene("litR", "Regulation", "Light-responsive transcription factor", "LitR / phytochrome signalling",
         "Turns on the photosynthesis genes in the light", 0.05, 0.02),
    Gene("ntrR", "Regulation", "Nutrient-starvation transcription factor", "NtrC / PhoB",
         "Induces the nutrient transporter when the cell is starved; represses itself", 0.06, 0.02),
    Gene("crp", "Regulation", "Carbon-starvation regulator (cAMP receptor protein)", "CRP–cAMP",
         "When sugar runs low: mobilise lipids, swim and digest food, stop storing fat", 0.05, 0.02),
    Gene("relA", "Regulation", "Alarmone (p)ppGpp synthetase", "RelA – stringent response",
         "When amino acids run low: repress ribosome synthesis, induce amino-acid synthesis", 0.05, 0.02),
    Gene("oxyR", "Regulation", "Redox-sensing transcription factor", "OxyR",
         "Senses reactive oxygen species and induces superoxide dismutase; represses itself", 0.05, 0.02),
    Gene("lhcA", "Light & carbon", "Light-harvesting antenna protein", "LHCII",
         "Captures photons for photosynthesis (too many photons make ROS)", 0.12, 0.003),
    Gene("rbcL", "Light & carbon", "Carbon-fixing enzyme", "RuBisCO large subunit",
         "Fixes CO₂ into sugar using light energy", 0.17, 0.003),
    Gene("gapA", "Light & carbon", "Glycolysis / respiration enzyme", "GAPDH",
         "Burns sugar to make ATP", 0.11, 0.003),
    Gene("amtB", "Nutrients & growth", "Nutrient transporter", "AmtB ammonium transporter",
         "Imports dissolved nutrients (costs ATP)", 0.2, 0.003),
    Gene("glnA", "Nutrients & growth", "Amino-acid synthetase", "Glutamine synthetase",
         "Makes amino acids from nutrients, sugar and ATP", 0.18, 0.003),
    Gene("rpsL", "Nutrients & growth", "Ribosomal protein", "Ribosomal protein S12",
         "Builds ribosomes, the machines that translate every protein (essential)", 0.5, 0.002),
    Gene("accA", "Storage", "Lipid synthesis enzyme", "Acetyl-CoA carboxylase",
         "Stores surplus sugar as lipid droplets", 0.06, 0.003),
    Gene("lipA", "Storage", "Lipase", "Lipase / lipolysis",
         "Mobilises lipid stores back into sugar", 0.12, 0.003),
    Gene("sodA", "Stress", "Superoxide dismutase", "SOD",
         "Detoxifies reactive oxygen species (ROS)", 0.2, 0.003),
    Gene("fliC", "Behaviour", "Flagellin", "Flagellin / dynein motor",
         "Builds the flagellum for swimming (burns ATP)", 0.1, 0.003),
    Gene("ctsB", "Behaviour", "Digestive protease", "Cathepsin B (lysosome)",
         "Digests engulfed food into amino acids and sugar", 0.15, 0.003),
]
HOUSEKEEPING = Gene("housekeeping", "Housekeeping", "Lumped housekeeping proteome", "Q sector",
                    "Everything else a cell must make (not editable)", 1.0, 0.002)
ALL_GENES = GENES + [HOUSEKEEPING]
G = len(GENES)
G1 = G + 1
GI = {g.key: i for i, g in enumerate(GENES)}
QI = G

# Regulatory edges: (target gene, regulator gene, sign, K, Hill n, basal level of an activated promoter)
REGULATION: list[tuple[str, str, int, float, float, float]] = [
    ("lhcA", "litR", +1, 0.15, 2.0, 0.08),
    ("rbcL", "litR", +1, 0.15, 2.0, 0.08),
    ("amtB", "ntrR", +1, 0.12, 2.0, 0.15),
    ("ntrR", "ntrR", -1, 0.25, 1.0, 0.0),
    ("lipA", "crp", +1, 0.12, 2.0, 0.08),
    ("fliC", "crp", +1, 0.12, 2.0, 0.15),
    ("ctsB", "crp", +1, 0.12, 2.0, 0.15),
    ("accA", "crp", -1, 0.12, 2.0, 0.0),
    ("rpsL", "relA", -1, 0.15, 2.0, 0.0),
    ("glnA", "relA", +1, 0.15, 2.0, 0.5),
    ("sodA", "oxyR", +1, 0.10, 2.0, 0.08),
    ("oxyR", "oxyR", -1, 0.25, 1.0, 0.0),
]
E = len(REGULATION)
_EDGE_T = np.array([GI[t] for t, *_ in REGULATION])
_EDGE_R = np.array([GI[r] for _, r, *_ in REGULATION])
_EDGE_S = np.array([e[2] for e in REGULATION])
_EDGE_K = np.array([e[3] for e in REGULATION])
_EDGE_N = np.array([e[4] for e in REGULATION])
_EDGE_B = np.array([e[5] for e in REGULATION])

METABOLITES = [
    ("N", "Nutrients (N, P)", "Internal pool of inorganic nutrients"),
    ("C", "Sugar", "Fixed carbon from photosynthesis, digestion or lipids"),
    ("ATP", "ATP", "Energy currency (ATP + ADP is conserved)"),
    ("AA", "Amino acids", "Building blocks for proteins"),
    ("LIP", "Lipids", "Energy store (oil droplets)"),
    ("ROS", "Reactive oxygen", "Toxic by-product of photosynthesis and respiration"),
]
M = len(METABOLITES)
S = 2 * G1 + M  # state size per cell
iN, iC, iA, iAA, iL, iR = (2 * G1 + k for k in range(M))

FLUXES = [
    ("photons", "Absorbed light"), ("fixation", "Carbon fixation"), ("respiration", "Respiration"),
    ("uptake", "Nutrient uptake"), ("aa_synthesis", "Amino-acid synthesis"), ("translation", "Translation"),
    ("lipogenesis", "Lipid synthesis"), ("lipolysis", "Lipid mobilisation"), ("digestion", "Digestion"),
    ("detox", "ROS detoxification"), ("ros_production", "ROS production"), ("motility", "Motility (ATP)"),
]
SIGNALS = [("ppGpp", "relA"), ("cAMP-CRP", "crp"), ("NtrR active", "ntrR"), ("OxyR active", "oxyR"),
           ("LitR active", "litR")]

K = {  # kinetic constants (per minute and arbitrary concentration units)
    "dm": 0.2, "K_mR": 0.5, "k_tl": 0.17, "K_AA": 0.5, "K_At": 2.0, "K_Rtl": 2.0, "K_Rp": 0.6, "c_tl": 4.0,
    "K_Atx": 1.0, "c_tx": 0.02, "sigma": 3.75, "K_ant": 8.0, "k_fix": 2.0, "K_Ci": 10.0, "n_pp": 0.5,
    "k_upt": 0.6, "K_Ne": 0.5, "K_Au": 2.0, "K_Ni": 4.0, "k_resp": 1.4, "K_C": 0.5, "K_ADP": 2.0, "n_resp": 4.0,
    "k_aa": 1.0, "K_Na": 0.5, "K_Ca": 0.5, "K_Aa": 2.0, "K_AAi": 5.0, "k_lip": 0.25, "K_Cl": 1.0, "K_Al": 2.0,
    "K_Lmax": 40.0, "k_lys": 0.3, "K_L": 1.0, "K_Cly": 0.5, "k_dig": 1.1, "K_F": 0.5, "k_sod": 0.6, "K_Rs": 0.2,
    "k_mot": 0.5, "K_Am": 2.0, "k_maint": 0.8, "k_rx": 0.04, "k_rr": 0.01, "k_rdec": 0.2, "A_tot": 10.0,
    "Kn_sig": 0.3, "KC_sig": 0.4, "KAA_sig": 0.3, "KR_sig": 0.15, "KI_sig": 0.3,
}

DEFAULT_ENV = {"light": 0.6, "nutrients": 1.0, "food": 0.3, "temperature": 20.0}
REFERENCE_ENV = dict(DEFAULT_ENV)  # used for the ecological read-out
BRIGHT_ENV = {**DEFAULT_ENV, "light": 1.3}

PERTURBATIONS = {
    "none": "No change (steady state)",
    "night": "Night: light switched off",
    "high_light": "High light: 2.5× sunlight (photo-oxidative stress)",
    "starvation": "Nutrient starvation: external nutrients drop 20-fold",
    "feast": "Feast: abundant food to digest",
    "oxidative_burst": "Oxidative burst: a pulse of ROS (like H₂O₂)",
    "drug_translation": "Drug: translation inhibitor (chloramphenicol-like, targets ribosomes)",
    "drug_respiration": "Drug: respiration inhibitor (targets GAPDH)",
    "drug_paraquat": "Drug: ROS generator (paraquat-like)",
}


# =============================================================================== sequences
def _make_cds(index: int, n_codons: int = 48) -> tuple[str, list[int]]:
    rng = np.random.default_rng(4242 + 31 * index)
    aas = list(_AA_FREQ)
    p = np.array([_AA_FREQ[a] for a in aas])
    p /= p.sum()
    protein = ["M"] + list(rng.choice(aas, size=n_codons - 1, p=p))
    active = sorted(int(x) for x in rng.choice(np.arange(8, n_codons - 6), size=3, replace=False))
    for k in active:
        protein[k] = str(rng.choice(list(_CATALYTIC)))
    codons = ["ATG"] + [str(rng.choice(_SYNONYMS[a])) for a in protein[1:]] + ["TAA"]
    return "".join(codons), active


_CDS = [_make_cds(i) for i in range(G)]
WT_SEQUENCES = {g.key: _CDS[i][0] for i, g in enumerate(GENES)}
ACTIVE_SITES = {g.key: _CDS[i][1] for i, g in enumerate(GENES)}
CORE_SITES = {
    g.key: [k for k, aa in enumerate(translate(WT_SEQUENCES[g.key])) if AA_CLASS.get(aa) == "hydrophobic" and k > 0]
    for g in GENES
}


def _aa3(aa: str) -> str:
    return THREE_LETTER.get(aa, "Xaa")


def analyse_sequence(gene: str, seq: str) -> dict:
    """Effect of an edited coding sequence on the protein (activity, stability, expression)."""
    wt = WT_SEQUENCES[gene]
    seq = "".join(seq.split()).upper()
    if not seq or set(seq) - set("ACGT") or len(seq) > 600:
        raise ValueError(f"{gene}: a coding sequence may only contain A, C, G and T")
    active, core = set(ACTIVE_SITES[gene]), set(CORE_SITES[gene])
    last_active = max(active)
    res = {"gene": gene, "activity": 1.0, "stability": 1.0, "expressed": True, "events": [],
           "protein": translate(seq), "wt_protein": translate(wt)}
    if seq == wt:
        return res

    def event(kind, dna, prot, effect):
        res["events"].append({"type": kind, "dna": dna, "protein": prot, "effect": effect})

    if len(seq) != len(wt):
        i = next((k for k in range(min(len(seq), len(wt))) if seq[k] != wt[k]), min(len(seq), len(wt)))
        diff = len(seq) - len(wt)
        c = i // 3
        ref = translate(wt)[c] if c < len(translate(wt)) else "*"
        dna = f"c.{i + 1}{'del' if diff < 0 else 'ins'}"
        if c == 0:
            res["expressed"] = False
            event("start-loss", dna, "p.Met1?", "no start codon: the protein is not made")
        elif diff % 3:
            if c <= last_active:
                res["activity"], res["stability"] = 0.0, 0.3
                event("frameshift", dna, f"p.{_aa3(ref)}{c + 1}fs", "frameshift before the active site: no function")
            else:
                res["activity"], res["stability"] = 0.8, 0.6
                event("frameshift", dna, f"p.{_aa3(ref)}{c + 1}fs", "late frameshift: altered C-terminus")
        else:
            if c in active:
                res["activity"] *= 0.05
                eff = "in-frame indel in the active site: activity almost lost"
            elif c in core:
                res["stability"] *= 0.5
                eff = "in-frame indel in the folded core: protein unstable"
            else:
                res["activity"] *= 0.9
                eff = "in-frame indel at the surface: mild"
            event("in-frame indel", dna, f"p.{_aa3(ref)}{c + 1}{'del' if diff < 0 else 'ins'}", eff)
        return res

    for c in range(len(wt) // 3):
        a, b = wt[3 * c : 3 * c + 3], seq[3 * c : 3 * c + 3]
        if a == b:
            continue
        ref, alt = GENETIC_CODE[a], GENETIC_CODE[b]
        diffs = [k for k in range(3) if a[k] != b[k]]
        dna = ";".join(f"c.{3 * c + k + 1}{a[k]}>{b[k]}" for k in diffs)
        prot = f"p.{_aa3(ref)}{c + 1}{_aa3(alt)}" if ref != alt else f"p.{_aa3(ref)}{c + 1}="
        if c == 0 and alt != "M":
            res["expressed"] = False
            event("start-loss", dna, "p.Met1?", "start codon destroyed: the protein is not made")
            break
        if ref == alt:
            event("synonymous", dna, prot, "silent: same amino acid, no effect on the protein")
        elif alt == "*":
            if c <= last_active:
                res["activity"], res["stability"] = 0.0, res["stability"] * 0.3
                event("nonsense", dna, prot, "premature stop before the active site: truncated, non-functional")
            else:
                res["activity"] *= 0.9
                res["stability"] *= 0.6
                event("nonsense", dna, prot, "premature stop after the active site: shortened protein")
            break
        elif ref == "*":
            res["stability"] *= 0.6
            event("stop-loss", dna, prot, "stop codon lost: read-through extension destabilises the protein")
        elif c in active:
            same = AA_CLASS.get(ref) == AA_CLASS.get(alt)
            res["activity"] *= 0.35 if same else 0.02
            event("missense", dna, prot, f"active-site residue changed ({'similar' if same else 'different'} "
                                         f"chemistry): activity ×{0.35 if same else 0.02}")
        elif c in core:
            same = AA_CLASS.get(ref) == AA_CLASS.get(alt)
            res["stability"] *= 0.8 if same else 0.4
            event("missense", dna, prot, f"buried core residue changed: stability ×{0.8 if same else 0.4}")
        else:
            res["activity"] *= 0.98
            event("missense", dna, prot, "surface residue changed: nearly neutral")
    return res


# =============================================================================== edits -> parameters
def parse_edits(edits: dict | None) -> tuple[dict, list[dict]]:
    """Validate user edits and turn them into model parameters (one cell)."""
    prom = np.ones(G1)
    rbs = np.ones(G1)
    mstab = np.ones(G1)
    pstab = np.ones(G1)
    act = np.ones(G1)
    edge_on = np.ones(E, bool)
    notes: list[dict] = []
    genes = (edits or {}).get("genes", {}) or {}
    for key, e in genes.items():
        if key not in GI:
            raise ValueError(f"unknown gene '{key}'")
        i = GI[key]
        e = e or {}
        if e.get("knockout"):
            prom[i] = 0.0
            notes.append({"gene": key, "type": "knockout", "effect": "gene deleted: no mRNA, no protein"})
        if "promoter" in e and not e.get("knockout"):
            v = float(np.clip(float(e["promoter"]), 0.0, 50.0))
            if v != 1.0:
                prom[i] = v
                notes.append({"gene": key, "type": "promoter", "effect": f"transcription ×{v:g}"})
        if "rnai" in e:
            v = float(np.clip(float(e["rnai"]), 0.01, 1.0))
            if v != 1.0:
                mstab[i] = v
                notes.append({"gene": key, "type": "RNAi", "effect": f"mRNA half-life ×{v:g} (knock-down)"})
        if e.get("sequence"):
            a = analyse_sequence(key, e["sequence"])
            act[i] *= a["activity"]
            pstab[i] *= a["stability"]
            if not a["expressed"]:
                rbs[i] = 0.0
            for ev in a["events"]:
                notes.append({"gene": key, **ev})
        for reg in e.get("remove_sites", []) or []:
            hits = [k for k, (t, r, *_) in enumerate(REGULATION) if t == key and r == reg]
            if not hits:
                raise ValueError(f"{key} has no {reg} binding site")
            for k in hits:
                edge_on[k] = False
            notes.append({"gene": key, "type": "cis-regulatory",
                          "effect": f"{reg} binding site deleted from the promoter"})
    return {"prom": prom, "rbs": rbs, "mstab": mstab, "pstab": pstab, "act": act, "edge_on": edge_on}, notes


def _env_with(env: dict, perturbation: str, dose: float) -> tuple[dict, dict]:
    """Environment after a perturbation, plus drug effects."""
    env = dict(env)
    drug = {"tl": 1.0, "resp": 1.0, "ros": 0.0}
    if perturbation == "night":
        env["light"] = 0.0
    elif perturbation == "high_light":
        env["light"] = max(env["light"], 0.6) * 2.5
    elif perturbation == "starvation":
        env["nutrients"] = env["nutrients"] / 20.0
    elif perturbation == "feast":
        env["food"] = max(env["food"], 0.3) * 6.0
    elif perturbation == "drug_translation":
        drug["tl"] = 1.0 / (1.0 + dose)
    elif perturbation == "drug_respiration":
        drug["resp"] = 1.0 / (1.0 + dose)
    elif perturbation == "drug_paraquat":
        drug["ros"] = 0.15 * dose
    return env, drug


# =============================================================================== dynamics
class Model:
    """Right-hand side and observables for one cell under fixed parameters and environment."""

    def __init__(self, params: dict, env: dict, drug: dict | None = None) -> None:
        self.p = params
        self.env = env
        self.drug = drug or {"tl": 1.0, "resp": 1.0, "ros": 0.0}
        self.q10 = 2.0 ** ((float(env.get("temperature", 20.0)) - 20.0) / 10.0)
        self.alpha = np.array([g.alpha for g in ALL_GENES]) * self.q10
        self.dp = np.array([g.dp for g in ALL_GENES])

    def evaluate(self, y: np.ndarray) -> dict:
        P, k, env = self.p, K, self.env
        q = self.q10
        y = np.maximum(y, 0.0)
        m, prot = y[:G1], y[G1 : 2 * G1]
        N, C, A, AA, L, R = y[iN], y[iC], y[iA], y[iAA], y[iL], y[iR]
        a = P["act"] * prot  # active protein
        I, Next, F = env["light"], env["nutrients"], env["food"]
        # --- signals sensed by the transcription factors
        tf = np.zeros(G1)
        tf[GI["litR"]] = a[GI["litR"]] * I / (k["KI_sig"] + I)
        tf[GI["ntrR"]] = a[GI["ntrR"]] * k["Kn_sig"] ** 2 / (k["Kn_sig"] ** 2 + N * N)
        tf[GI["crp"]] = a[GI["crp"]] * k["KC_sig"] ** 2 / (k["KC_sig"] ** 2 + C * C)
        tf[GI["relA"]] = a[GI["relA"]] * k["KAA_sig"] ** 2 / (k["KAA_sig"] ** 2 + AA * AA)
        tf[GI["oxyR"]] = a[GI["oxyR"]] * R * R / (k["KR_sig"] ** 2 + R * R)
        # --- transcription with Hill-type regulation
        x = (tf[_EDGE_R] / _EDGE_K) ** _EDGE_N
        f_act = (_EDGE_B + x) / (1.0 + x)
        f_rep = 1.0 / (1.0 + x)
        f = np.where(_EDGE_S > 0, np.where(P["edge_on"], f_act, _EDGE_B), np.where(P["edge_on"], f_rep, 1.0))
        h = np.ones(G1)
        np.multiply.at(h, _EDGE_T, f)
        tx = self.alpha * P["prom"] * h * A / (k["K_Atx"] + A)
        # --- translation: ribosomes shared by all messages
        w = P["rbs"] * m
        W = w.sum()
        share = w / (k["K_mR"] + W)
        v_tl = (k["k_tl"] * q * a[GI["rpsL"]] * self.drug["tl"] * AA / (k["K_AA"] + AA) * A / (k["K_At"] + A)
                / (1.0 + R / k["K_Rtl"]))
        deg = self.dp / P["pstab"] * (1.0 + R / k["K_Rp"])
        Ptot = max(prot.sum(), 1e-9)
        mu = max(0.0, (v_tl * share.sum() - (deg * prot).sum()) / Ptot)
        # --- metabolism
        aL = a[GI["lhcA"]]
        # Light reactions feed carbon fixation. Fixation saturates (and is inhibited by its own
        # product, sugar), and photons that cannot be used become ROS (photo-inhibition).
        phi = I * k["sigma"] * aL / (1.0 + aL / k["K_ant"])
        vmax_fix = k["k_fix"] * q * a[GI["rbcL"]] * k["K_Ci"] / (k["K_Ci"] + C)
        v_fix = phi * vmax_fix / (phi + vmax_fix + 1e-12)
        excess = phi - v_fix
        ADP = max(k["A_tot"] - A, 0.0)
        v_resp = k["k_resp"] * q * a[GI["gapA"]] * self.drug["resp"] * C / (k["K_C"] + C) * ADP / (k["K_ADP"] + ADP)
        # Transport is throttled when the internal pool is full (as GlnK throttles AmtB).
        v_upt = (k["k_upt"] * q * a[GI["amtB"]] * Next / (k["K_Ne"] + Next) * A / (k["K_Au"] + A)
                 * k["K_Ni"] / (k["K_Ni"] + N))
        # End-product feedback inhibition of amino-acid synthesis.
        v_aa = (k["k_aa"] * q * a[GI["glnA"]] * N / (k["K_Na"] + N) * C / (k["K_Ca"] + C) * A / (k["K_Aa"] + A)
                * k["K_AAi"] / (k["K_AAi"] + AA))
        # Lipid droplets fill up; lipolysis is switched off while sugar is plentiful (no futile cycle).
        v_lip = (k["k_lip"] * q * a[GI["accA"]] * C / (k["K_Cl"] + C) * A / (k["K_Al"] + A)
                 * k["K_Lmax"] / (k["K_Lmax"] + L))
        v_lys = k["k_lys"] * q * a[GI["lipA"]] * L / (k["K_L"] + L) * k["K_Cly"] / (k["K_Cly"] + C)
        v_dig = k["k_dig"] * q * a[GI["ctsB"]] * F / (k["K_F"] + F)
        v_sod = k["k_sod"] * q * a[GI["sodA"]] * R / (k["K_Rs"] + R)
        v_mot = k["k_mot"] * q * a[GI["fliC"]] * A / (k["K_Am"] + A)
        v_m = k["k_maint"] * q * A / (k["K_Am"] + A)
        ros = k["k_rx"] * excess + k["k_rr"] * v_resp + self.drug["ros"]
        recycle = 0.8 * (deg * prot).sum()
        d = np.empty(S)
        d[:G1] = tx - (K["dm"] / P["mstab"] + mu) * m
        d[G1 : 2 * G1] = v_tl * share - (deg + mu) * prot
        d[iN] = v_upt + 0.2 * v_dig - v_aa - mu * N
        d[iC] = v_fix + v_lys + 0.4 * v_dig - v_resp - v_aa - v_lip - mu * C
        d[iA] = (k["n_resp"] * v_resp + k["n_pp"] * v_fix - 0.5 * v_upt - v_aa - v_lip - k["c_tl"] * v_tl
                 - k["c_tx"] * tx.sum()
                 - v_mot - v_m)
        d[iAA] = v_aa + 0.4 * v_dig + recycle - v_tl - mu * AA
        d[iL] = v_lip - v_lys - mu * L
        d[iR] = ros - v_sod - k["k_rdec"] * R - mu * R
        return {
            "d": d, "mu": mu, "tx": tx, "tf": tf,
            "fluxes": {"photons": phi, "fixation": v_fix, "respiration": v_resp, "uptake": v_upt,
                       "aa_synthesis": v_aa, "translation": v_tl, "lipogenesis": v_lip, "lipolysis": v_lys,
                       "digestion": v_dig, "detox": v_sod, "ros_production": ros, "motility": v_mot},
            "motor": v_mot / max(k["k_mot"] * q, 1e-12),
        }

    def rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        return self.evaluate(y)["d"]


def initial_state() -> np.ndarray:
    y = np.zeros(S)
    alpha = np.array([g.alpha for g in ALL_GENES])
    y[:G1] = alpha / K["dm"] * 0.5
    y[G1 : 2 * G1] = 100.0 * alpha / alpha.sum()
    y[iN], y[iC], y[iA], y[iAA], y[iL], y[iR] = 1.0, 1.0, 7.0, 1.0, 2.0, 0.05
    return y


def _integrate(model: Model, y0: np.ndarray, t_end: float, n_points: int = 0):
    t_eval = np.linspace(0.0, t_end, n_points) if n_points else None
    sol = solve_ivp(model.rhs, (0.0, t_end), y0, method="LSODA", rtol=1e-5, atol=1e-7, t_eval=t_eval)
    if not sol.success:
        raise RuntimeError(f"virtual cell integration failed: {sol.message}")
    return sol


def steady_state(params: dict, env: dict, drug: dict | None = None, y0: np.ndarray | None = None,
                 t_end: float = 4000.0) -> np.ndarray:
    model = Model(params, env, drug)
    sol = _integrate(model, initial_state() if y0 is None else y0, t_end)
    return np.maximum(sol.y[:, -1], 0.0)


# =============================================================================== read-outs
def observe(params: dict, env: dict, y: np.ndarray, drug: dict | None = None) -> dict:
    model = Model(params, env, drug)
    ev = model.evaluate(y)
    prot = y[G1 : 2 * G1]
    Ptot = max(prot.sum(), 1e-9)
    names = [g.key for g in GENES]
    A = y[iA]
    return {
        "transcriptome": {n: float(y[i]) for i, n in enumerate(names)},
        "proteome": {n: float(prot[i]) for i, n in enumerate(names)},
        "proteome_fraction": {**{n: float(prot[i] / Ptot) for i, n in enumerate(names)},
                              "housekeeping": float(prot[QI] / Ptot)},
        "metabolome": {key: float(y[2 * G1 + j]) for j, (key, *_) in enumerate(METABOLITES)},
        "signals": {name: float(ev["tf"][GI[g]]) for name, g in SIGNALS},
        "fluxes": {k: float(v) for k, v in ev["fluxes"].items()},
        "phenome": {
            "growth_rate": float(ev["mu"]),
            "doubling_time": float(math.log(2) / ev["mu"]) if ev["mu"] > 1e-6 else None,
            "energy_charge": float(A / K["A_tot"]),
            "ros": float(y[iR]),
            "lipid_store": float(y[iL]),
            "ribosome_fraction": float(prot[GI["rpsL"]] / Ptot),
            "motility": float(ev["motor"]),
            "viable": bool(ev["mu"] > 0.002 and A > 0.5),
        },
    }


def _log2fc(a: dict, b: dict) -> dict:
    return {k: float(np.log2((b[k] + 1e-4) / (a[k] + 1e-4))) for k in a}


def _round(x, nd: int = 4):
    if isinstance(x, dict):
        return {k: _round(v, nd) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v, nd) for v in x]
    if isinstance(x, float):
        return float(f"{x:.{nd}g}") if math.isfinite(x) else None
    return x


def _env_key(env: dict) -> tuple:
    e = {**DEFAULT_ENV, **(env or {})}
    return tuple(round(float(e[k]), 6) for k in ("light", "nutrients", "food", "temperature"))


def _env_from_key(key: tuple) -> dict:
    return dict(zip(("light", "nutrients", "food", "temperature"), key, strict=True))


def _timecourse(params: dict, env: dict, perturbation: str, dose: float, at: float, duration: float,
                n_points: int = 160) -> dict:
    y0 = steady_state(params, env)
    env2, drug = _env_with(env, perturbation, dose)
    n1 = max(2, int(n_points * at / duration))
    m1 = Model(params, env)
    s1 = _integrate(m1, y0, at, n1)
    y_at = s1.y[:, -1].copy()
    if perturbation == "oxidative_burst":
        y_at[iR] += 2.5
    m2 = Model(params, env2, drug)
    s2 = _integrate(m2, y_at, duration - at, max(2, n_points - n1))
    t = np.concatenate([s1.t, at + s2.t])
    Y = np.concatenate([s1.y, s2.y], axis=1)
    mu = [m1.evaluate(Y[:, j])["mu"] if t[j] <= at else m2.evaluate(Y[:, j])["mu"] for j in range(len(t))]
    fl = [m1.evaluate(Y[:, j])["fluxes"] if t[j] <= at else m2.evaluate(Y[:, j])["fluxes"] for j in range(len(t))]
    series = {f"mRNA:{g.key}": Y[i].tolist() for i, g in enumerate(GENES)}
    series.update({f"protein:{g.key}": Y[G1 + i].tolist() for i, g in enumerate(GENES)})
    series.update({f"metabolite:{key}": Y[2 * G1 + j].tolist() for j, (key, *_) in enumerate(METABOLITES)})
    series["phenome:growth_rate"] = mu
    for name in ("fixation", "respiration", "translation", "uptake", "digestion", "ros_production"):
        series[f"flux:{name}"] = [f[name] for f in fl]
    return {"t": t.tolist(), "series": series, "before": observe(params, env, y0),
            "after": observe(params, env2, np.maximum(Y[:, -1], 0.0), drug)}


@lru_cache(maxsize=32)
def _wild_type_cached(env_key: tuple, perturbation: str, dose: float, at: float, duration: float) -> dict:
    wt, _ = parse_edits(None)
    return _timecourse(wt, _env_from_key(env_key), perturbation, dose, at, duration)


def simulate(edits: dict | None = None, env: dict | None = None, perturbation: str = "none", dose: float = 3.0,
             duration: float = 240.0, at: float = 40.0) -> dict:
    """Wild type versus edited cell: steady-state omics, a perturbation time course, mutation report."""
    if perturbation not in PERTURBATIONS:
        raise ValueError(f"unknown perturbation '{perturbation}'")
    duration = float(np.clip(duration, 30.0, 2000.0))
    at = float(np.clip(at, 0.0, duration - 10.0))
    dose = float(np.clip(dose, 0.0, 100.0))
    key = _env_key(env or {})
    params, notes = parse_edits(edits)
    wt = _wild_type_cached(key, perturbation, dose, at, duration)
    mut = wt if not notes else _timecourse(params, _env_from_key(key), perturbation, dose, at, duration)
    out = {
        "environment": _env_from_key(key),
        "perturbation": {"type": perturbation, "at": at, "dose": dose, "label": PERTURBATIONS[perturbation]},
        "mutations": notes,
        "t": wt["t"],
        "wild_type": {"series": wt["series"], "before": wt["before"], "after": wt["after"]},
        "mutant": {"series": mut["series"], "before": mut["before"], "after": mut["after"]},
    }
    out["log2fc"] = {
        layer: _log2fc(wt["before"][layer], mut["before"][layer])
        for layer in ("transcriptome", "proteome", "metabolome", "fluxes")
    }
    out["ecology"] = ecology(edits)
    return _round(out)


@lru_cache(maxsize=4)
def _reference_wt() -> tuple[dict, dict]:
    wt, _ = parse_edits(None)
    ref = observe(wt, REFERENCE_ENV, steady_state(wt, REFERENCE_ENV))
    bright = observe(wt, BRIGHT_ENV, steady_state(wt, BRIGHT_ENV))
    return ref, bright


def ecology(edits: dict | None) -> dict:
    """Map the cell's molecular phenotype onto the organism-level multipliers used in the dish."""
    params, notes = parse_edits(edits)
    ref_wt, bright_wt = _reference_wt()
    if not notes:
        ref, bright = ref_wt, bright_wt
    else:
        ref = observe(params, REFERENCE_ENV, steady_state(params, REFERENCE_ENV))
        bright = observe(params, BRIGHT_ENV, steady_state(params, BRIGHT_ENV))

    def ratio(a, b, lo=0.0, hi=3.0):
        return float(np.clip((a + 1e-9) / (b + 1e-9), lo, hi))

    mult = {
        "photosynthesis": ratio(ref["fluxes"]["fixation"], ref_wt["fluxes"]["fixation"]),
        "digestion": ratio(ref["fluxes"]["digestion"], ref_wt["fluxes"]["digestion"]),
        "motility": ratio(ref["phenome"]["motility"], ref_wt["phenome"]["motility"]),
        "storage": ratio(ref["phenome"]["lipid_store"], ref_wt["phenome"]["lipid_store"], 0.2),
        "growth": ratio(ref["phenome"]["growth_rate"], ref_wt["phenome"]["growth_rate"], 0.02),
        "stress": ratio(bright["phenome"]["ros"], bright_wt["phenome"]["ros"], 1.0, 20.0),
    }
    return {
        "multipliers": _round(mult),
        "viable": bool(ref["phenome"]["viable"]),
        "growth_rate": _round(ref["phenome"]["growth_rate"]),
        "growth_rate_wt": _round(ref_wt["phenome"]["growth_rate"]),
    }


ECO_KEYS = ["photosynthesis", "digestion", "motility", "storage", "growth", "stress"]


# =============================================================================== presets & description
def _point_mutation(gene: str, want: str) -> str:
    """Build a one-base edit of ``gene`` of the requested kind ("nonsense", "synonymous")."""
    seq = WT_SEQUENCES[gene]
    last = max(ACTIVE_SITES[gene])
    for c in range(1, last if want == "nonsense" else len(seq) // 3 - 1):
        codon = seq[3 * c : 3 * c + 3]
        for pos in range(3):
            for base in "ACGT":
                if base == codon[pos]:
                    continue
                new = codon[:pos] + base + codon[pos + 1 :]
                ref, alt = GENETIC_CODE[codon], GENETIC_CODE[new]
                if (want == "nonsense" and alt == "*") or (want == "synonymous" and alt == ref and c > 5):
                    return seq[: 3 * c] + new + seq[3 * c + 3 :]
    raise RuntimeError(f"no {want} mutation found in {gene}")


def _missense_active(gene: str) -> str:
    seq = WT_SEQUENCES[gene]
    c = ACTIVE_SITES[gene][0]
    codon = seq[3 * c : 3 * c + 3]
    for pos in range(3):
        for base in "ACGT":
            new = codon[:pos] + base + codon[pos + 1 :]
            alt = GENETIC_CODE[new]
            if alt not in ("*", GENETIC_CODE[codon]) and AA_CLASS.get(alt) == AA_CLASS.get(GENETIC_CODE[codon]):
                return seq[: 3 * c] + new + seq[3 * c + 3 :]
    raise RuntimeError("no missense found")


def presets() -> list[dict]:
    return [
        {"key": "wild_type", "name": "Wild type", "edits": {"genes": {}}, "perturbation": "none",
         "lesson": "The reference cell. Every other experiment is compared with it."},
        {"key": "sodA_ko", "name": "ΔsodA: no ROS defence", "edits": {"genes": {"sodA": {"knockout": True}}},
         "perturbation": "high_light",
         "lesson": "Without superoxide dismutase, bright light makes ROS pile up. Proteins are oxidised and growth "
                   "collapses. In the dish this strain is burnt by bright patches."},
        {"key": "relA_ko", "name": "ΔrelA: no stringent response", "edits": {"genes": {"relA": {"knockout": True}}},
         "perturbation": "starvation",
         "lesson": "Without the ppGpp alarm the cell keeps making ribosomes during starvation, so amino acids and "
                   "growth crash harder."},
        {"key": "rpsL_ko", "name": "ΔrpsL: essential gene", "edits": {"genes": {"rpsL": {"knockout": True}}},
         "perturbation": "none",
         "lesson": "No ribosomes means no translation, so no protein can be made. Deleting an essential gene "
                   "is lethal."},
        {"key": "litR_ko", "name": "ΔlitR: light-blind", "edits": {"genes": {"litR": {"knockout": True}}},
         "perturbation": "night",
         "lesson": "The light regulator is gone, so antenna and RuBisCO stay at basal levels and photosynthesis "
                   "falls. The cell lives on digestion."},
        {"key": "fliC_burden", "name": "fliC ×8: expression burden", "edits": {"genes": {"fliC": {"promoter": 8}}},
         "perturbation": "none",
         "lesson": "Over-expressing one protein takes ribosomes away from all the others (proteome allocation). "
                   "The cell swims more but grows more slowly."},
        {"key": "amtB_nonsense", "name": "amtB nonsense mutation",
         "edits": {"genes": {"amtB": {"sequence": _point_mutation("amtB", "nonsense")}}},
         "perturbation": "starvation",
         "lesson": "A premature stop codon destroys the transporter. The starved cell raises amtB mRNA even higher, "
                   "but the protein is useless: the transcriptome and the proteome disagree."},
        {"key": "sodA_silent", "name": "sodA synonymous (silent) mutation",
         "edits": {"genes": {"sodA": {"sequence": _point_mutation("sodA", "synonymous")}}},
         "perturbation": "high_light", "lesson": "The DNA changed but the protein did not, so nothing happens."},
        {"key": "gapA_missense", "name": "gapA active-site missense",
         "edits": {"genes": {"gapA": {"sequence": _missense_active("gapA")}}}, "perturbation": "none",
         "lesson": "A conservative amino-acid change in the catalytic site leaves GAPDH partly active. Respiration "
                   "slows, energy charge falls and growth suffers. Try a radical change in the DNA editor for a "
                   "near-null allele."},
        {"key": "sodA_cis", "name": "sodA promoter: OxyR site deleted",
         "edits": {"genes": {"sodA": {"remove_sites": ["oxyR"]}}}, "perturbation": "high_light",
         "lesson": "A cis-regulatory mutation. The SOD gene is intact but OxyR can no longer switch it on, so ROS "
                   "stays high in bright light. Compare it with the trans-acting ΔoxyR."},
        {"key": "crp_rnai", "name": "crp RNAi knock-down", "edits": {"genes": {"crp": {"rnai": 0.05}}},
         "perturbation": "night",
         "lesson": "With little CRP the cell cannot mobilise its lipids or start foraging when sugar runs out "
                   "at night."},
        {"key": "accA_oil", "name": "accA ×6: oil strain (biotech)", "edits": {"genes": {"accA": {"promoter": 6}}},
         "perturbation": "none",
         "lesson": "Metabolic engineering for biofuels: more lipid synthesis fills the cell with oil, at a cost to "
                   "growth."},
        {"key": "ntrR_nar", "name": "ntrR negative autoregulation removed",
         "edits": {"genes": {"ntrR": {"remove_sites": ["ntrR"]}}}, "perturbation": "starvation",
         "lesson": "Negative autoregulation keeps a regulator's level in check and speeds its response "
                   "(Rosenfeld et al. 2002). Without the binding site NtrR rises; compare amtB after starvation."},
    ]


def describe() -> dict:
    return {
        "genes": [
            {"key": g.key, "module": g.module, "product": g.product, "analog": g.analog, "role": g.role,
             "sequence": WT_SEQUENCES[g.key], "protein": translate(WT_SEQUENCES[g.key]),
             "active_sites": ACTIVE_SITES[g.key], "core_sites": CORE_SITES[g.key],
             "regulators": [{"regulator": r, "sign": s} for t, r, s, *_ in REGULATION if t == g.key],
             "targets": [{"target": t, "sign": s} for t, r, s, *_ in REGULATION if r == g.key]}
            for g in GENES
        ],
        "metabolites": [{"key": k, "name": n, "desc": d} for k, n, d in METABOLITES],
        "fluxes": [{"key": k, "name": n} for k, n in FLUXES],
        "signals": [{"name": n, "gene": g} for n, g in SIGNALS],
        "perturbations": [{"key": k, "label": v} for k, v in PERTURBATIONS.items()],
        "environment": DEFAULT_ENV,
        "ecology_keys": ECO_KEYS,
        "genetic_code": GENETIC_CODE,
        "aa_class": AA_CLASS,
        "presets": presets(),
    }
