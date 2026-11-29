# The biology of Lifesynth Cell

This document states every biological assumption in the engine: the equation, the parameter that
controls it (`WorldConfig` field, see `backend/lifesynth/config.py`), and the literature behind it.
If you disagree with an assumption, open a **Biology proposal** issue. That is how this model
improves.

> Units: 1 length unit = 1 cell radius; 1 tick ≈ a few seconds of microbial time; biomass is
> measured in "nutrient units", and dissolved nutrients and organic matter use the same currency.

---

## 1. Matter cycles, energy flows

The dish is a **closed system for matter**. Four pools always add up to `total_biomass`:

```
dissolved nutrients (grid) + algae + detritus + living organisms (reserve + cell structure) = constant
```

| Process | Transfer | Code |
|---|---|---|
| Photosynthesis | nutrients → organism reserve | `World._photosynthesis` |
| Algal growth & seeding | nutrients → algae | `World._photosynthesis`, `_food_dynamics` |
| Feeding | algae/detritus → reserve (assimilated) + nutrients (egested) | `World._feed` |
| Predation | prey reserve → predator reserve + nutrients | `World._predation` |
| Respiration, repair, signalling | reserve → nutrients | `World._metabolism` |
| Development | reserve → cell structure | `World._develop` |
| Reproduction | parent reserve → offspring structure + reserve | `World._birth` |
| Death | structure + reserve → detritus | `World._remove_dead` |
| Decomposition | detritus/algae → nutrients | `World._food_dynamics` |

**Light is the only energy input.** It sets the *rate* at which nutrients can be fixed, but adds
no matter. `tests/test_world.py::test_biomass_is_conserved` checks conservation to a relative 10⁻⁸
after hundreds of ticks. *Reference: Lindeman 1942, "The trophic-dynamic aspect of ecology".*

## 2. Light

```
L(x, y, t) = intensity · day(t) · spatial(x, y)
day(t)     = night + (1 − night) · ½(1 − cos 2π t/day_length)          (0 = midnight, ½ = noon)
spatial    = 0.28 + Σ_k a_k exp(−|p − c_k(t)|² / 2σ_k²)                (3 drifting bright patches)
```

Parameters: `light_intensity`, `day_length`, `night_light`, `light_pattern`, `light_patch_speed`.
Day–night forcing makes energy storage (lipocytes) worth having. Drifting patches make the habitat
heterogeneous, which rewards phototaxis and creates niches.

**Self-shading (Lambert–Beer).** Photosynthesisers in one patch of water share its light:

```
L_eff = L · exp(−k · Σ absorber area / patch area)        (k = light_attenuation)
```

This density dependence stops autotrophs from growing without limit, as light limitation does in
real phytoplankton.

## 3. Nutrient uptake and photosynthesis

```
P = photosynthesis_rate · photo_capacity · cell_area · L_eff · N / (K + N)
```

`N / (K + N)` is the **Michaelis–Menten / Monod** saturating uptake (`michaelis_k` = half-saturation
constant). Photocytes and algae draw on the same grid cell. When demand exceeds supply, every
consumer gets the same fraction, so the pool never goes negative.
*References: Michaelis & Menten 1913; Monod 1949.*

Algae grow **logistically**: `dE/dt = r · L · N/(K+N) · E · (1 − E/E_max)` (`algae_growth`,
`algae_max_energy`; Verhulst 1838).

## 4. Diffusion

Dissolved nutrients and pheromones obey **Fick's second law**, `∂C/∂t = D ∇²C`. The solver uses an
explicit flux form that conserves mass exactly and is restricted to the circular dish:

```
flux(i→j) = D (C_j − C_i)   for neighbouring cells i, j that are both inside the dish
```

It is stable for D ≤ 0.25 (`nutrient_diffusion`, `pheromone_diffusion`). Pheromones also decay
(`pheromone_decay`).

## 5. Metabolism

```
cost_basal = basal_metabolism · (Σ upkeep_i · area)^kleiber_exponent · Q10^((T − 20)/10) · (1 + 0.25·lifespan_gene)
cost_motion = movement_cost · motor_capacity · (|thrust| + 0.4|turn|)
```

- **Kleiber's law**: metabolic rate ∝ M^0.75, so larger organisms are cheaper per cell, an
  economy of scale for multicellularity. *Kleiber 1932; West, Brown & Enquist 1997.*
- **Q10 = 2** by default: metabolism doubles for every 10 °C (`temperature`, `q10`). The test
  `test_temperature_raises_metabolic_cost` checks this.
- **Upkeep per cell type** differs. Neural and sensory tissue (oculocytes) is expensive; storage
  (lipocytes) is cheap.
- The **disposable-soma** term makes long-lived genotypes pay more maintenance. *Kirkwood 1977.*

## 6. Cell types and division of labour

| Type | Function | Capacity | Upkeep | Biological analogue |
|---|---|---|---|---|
| Protocyte | everything, weakly | photo 0.15, motor 0.32, feed 0.32 | 1.0 | *Chlamydomonas*-like ancestral unicell |
| Photocyte | photosynthesis | photo 1.0 | 0.6 | chloroplast-rich somatic cell (*Volvox*) |
| Flagellocyte | swimming | motor 1.0 | 1.1 | flagellated somatic cell |
| Phagocyte | eating and biting | feed 1.0 | 1.0 | cytostome, phagocytic cell |
| Oculocyte | sensing | +range | 1.3 | *Euglena* eyespot (stigma) and chemoreceptors |
| Spinocyte | defence | spines | 1.25 | extrusomes, spines |
| Lipocyte | storage | +5 reserve | 0.45 | lipid-storing cell |

The protocyte's capacities sum to less than one specialist's (0.79 < 1.0). Under this **convex
trade-off**, colonies that divide labour can outcompete generalists, which is the core argument for
why differentiated multicellularity pays. *Kirk 2005; Michod 2007.*

## 7. Development

The body-plan chromosome is a list of cell genes `(parent, direction, type)` on a hexagonal lattice.
The zygote is cell 0. When an organism has spare energy beyond its `growth_reserve` gene, and at
most once every `growth_interval` ticks, the next gene runs: cell `parent` divides, and the
daughter **stays attached** in hex direction `dir` and **differentiates** into `type`. If the site is
taken, the daughter rotates to the next free neighbour (**developmental plasticity**).

This is **clonal multicellularity by persistent adhesion of daughter cells**, the route snowflake
yeast takes when *ACE2* is disrupted (Ratcliff et al. 2015).

## 8. Reproduction and life history

- **Fission (asexual).** When fully developed and above `repro_threshold` × capacity, the parent
  builds one zygote cell and endows it with `offspring_investment` × its spare reserve. Many cheap
  offspring or few well-provisioned ones is the **r/K trade-off**, and it evolves.
- **Sex.** Two touching, mature, willing organisms (brain output `mate` > 0) whose traits differ
  by less than `mate_compatibility` (**reproductive isolation**) each pay half. The child's traits
  cross over uniformly; **hidden neurons are inherited whole** (functional units); the body plan
  comes intact from one parent, because developmental programs only work as a set.

## 9. Heredity and mutation

| Mutation | Probability (per birth) | Effect |
|---|---|---|
| Trait point mutation | 1.5 × `mutation_rate` per gene | Gaussian step, reflected into [0, 1] |
| Synaptic drift | `mutation_rate` per weight | Gaussian step of size `mutation_size` |
| Synapse loss | 4% of `mutation_rate` | weight set to 0 |
| Cell-fate change | body-plan event, 36% | a cell gene changes type |
| Division direction / parent | 18% / 10% | the cell moves within the body |
| **Gene duplication** | 26% | one more cell (raw material for new parts; *Ohno 1970*) |
| Deletion | 10% | one cell fewer |

`mutation_rate` and `mutation_size` are themselves genes, so **evolvability evolves**. The global
`mutation_scale` multiplies every lineage's rate for experiments.

## 10. Response to stimuli: the brain

Each organism has a recurrent neural network with 27 inputs, 12 tanh hidden neurons that remember
their previous state, and 5 outputs:

- **Inputs**: energy, health, age, maturity; local light, nutrients and pheromone; distance and
  direction of the nearest algae, detritus and organism; that organism's **kinship**
  (*Hamilton 1964*), relative size and diet; **light and nutrient gradients** (phototaxis and
  chemotaxis); pain; an internal clock; forward speed.
- **Outputs**: thrust, turn, attack, mate, pheromone.

Perception range grows with the number of oculocytes, which costs energy. The founders' brains are
hand-wired (`presets.py`, `BrainBuilder`) and then left to evolution.

## 11. Locomotion at low Reynolds number

Microbes live where viscosity dominates inertia, so motion is **overdamped** (*Purcell 1977*):

```
v ← (v + F/m) / (1 + γ/m),   γ = drag · size · √n_cells          (Stokes drag ∝ radius of the colony)
F = thrust · motor_capacity · thrust_force · heading
```

Drag grows with the colony radius (about √cells) while thrust grows with the number of
flagellocytes, so **larger colonies swim faster per flagellum**. Faster swimming is one proposed
advantage of multicellularity. **Brownian motion** is added with amplitude ∝ √(kT/γ)
(Stokes–Einstein).

## 12. Feeding, digestion and predation

- **Digestive trade-off**: `eff_algae = 0.6·(1−diet)^1.2`, `eff_meat = 0.85·diet^1.2`. Plant matter
  is assimilated less efficiently than meat, as in real herbivores and carnivores. Food with
  efficiency below 10% is not eaten. The unassimilated part is egested as nutrients.
- **Predation**: a phagocyte whose organism's `attack` output is positive bites the cells it
  touches. The bite drains the prey's reserve and wounds its tissue (`bite_damage`).
- **Size refuge / gape limitation**: the bite strength is multiplied by `clip(2·m_pred/m_prey − 0.5, 0, 1)`.
  Prey up to about 1.3× the predator's mass are bitten at full strength, heavier prey less, and prey
  more than 4× heavier are immune. Predation can therefore **select for colonies**, as a phagotrophic flagellate selected
  *Chlorella* to become colonial in Boraas, Seale & Boxhorn (1998). Toggle it with `size_refuge`.
- **Spines**: biting a spinocyte fails and wounds the attacker (`spine_damage`).

## 13. Homeostasis, ageing and death

- **Starvation**: if the reserve cannot pay the metabolic bill, health falls by 0.004 per tick.
- **Repair**: with a reserve above 25%, health regenerates and costs energy.
- **Ageing**: the **Gompertz–Makeham** hazard per tick is `λ + a·e^(b·age/L)` with `b = 6` and `a`
  chosen so the cumulative hazard reaches about 1 at the genetic lifespan `L`. *Gompertz 1825.*
- **Death** turns structure and reserve into detritus particles, which decompose at `meat_decay`.

## 14. Speciation and phylogeny

Genetic distance is `0.5·Δtraits + 0.3·Δbody plan + 0.2·Δbrain`, with the body-plan term
normalised by body size. A newborn whose genome is further than `speciation_threshold` from its
species' **founder** founds a new species. It gets a generated **binomial name**: the genus from its
dominant cell type and body size (*Chloro-coccus*, *Phago-sphaera*, …), plus a random epithet. The
registry records parents, births, extinctions and population peaks, which makes up the phylogeny.

## 15. Cellular automata (CA Lab)

- **Game of Life**: B3/S23 on a torus. The Gosper gun has period 30 (tested).
- **Lenia**: `A ← clip(A + (1/T)·G(K∗A), 0, 1)`, `G(u) = 2·exp(−(u−μ)²/2σ²) − 1`, with the
  ring kernel `K(r) = exp(4 − 1/(r(1−r)))` normalised. *Orbium* (R = 13, T = 10, μ = 0.15,
  σ = 0.015) glides with constant mass (tested). *Chan 2019, Complex Systems 28(3).*

---

## Known simplifications (help wanted)

- Bodies are rigid. Real colonies bend, and multicellular mechanics such as packing stress and
  fracture matter (Jacobeen et al. 2017).
- There is no germline: every cell of a body shares one genome and one reproductive fate.
- Development is a fixed list of genes, not a gene regulatory network.
- Pheromones are one generic channel, and there is no quorum-sensing threshold logic.
- Temperature is uniform in space.
- Parameters are plausible but **not yet calibrated** against measured protist physiology.
