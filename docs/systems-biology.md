# Gene Lab: interactive systems biology

The **Gene Lab** tab is a virtual cell whose genome you can edit. You can then follow the
consequences through every layer of biological organisation:

```
GENOME ─transcription→ TRANSCRIPTOME ─translation→ PROTEOME ─catalysis→ METABOLOME
   ↑                                                                        │
   └──────── regulation: transcription factors sense the metabolome ────────┘
                                         ↓
                    PHENOME (growth, energy, stress, motility)
                                         ↓
              ECOLOGY: release the strain into the dish and let selection judge it
```

Systems biology studies how these layers *together* produce a phenotype. Usually only one
layer is measured at a time, at great cost. In the Gene Lab every layer is visible at once,
and an experiment takes about one second.

> **Honest scope.** This is a coarse-grained teaching and research model: 16 genes, 6
> metabolites, arbitrary concentration units. Its parameters are plausible but not fitted to a
> real organism. Use it to understand *mechanisms* and *principles*, not to predict
> measurements.

## 1. The model in one page

| Layer | What is simulated | Equation (per gene *i*) |
|---|---|---|
| Genome | promoter strength, transcription-factor binding sites, ribosome-binding site, an abridged coding sequence | edits change α, regulation, translation, activity and stability |
| Transcriptome | mRNA made by RNA polymerase, degraded and diluted | `dmᵢ/dt = αᵢ·promoterᵢ·Π hᵢⱼ(TFⱼ)·ATP/(K+ATP) − (δm/stabilityᵢ + μ)·mᵢ` |
| Proteome | ribosomes, themselves gene products, shared by all mRNAs | `dpᵢ/dt = v_tl·mᵢ/(K+Σm) − (δpᵢ·(1+ROS/K) + μ)·pᵢ` |
| Metabolome | Michaelis–Menten reactions catalysed by the proteins | e.g. `v_resp = k·GAPDH·S/(K+S)·ADP/(K+ADP)` |
| Regulation | 5 transcription factors, each sensing one metabolite | Hill functions `h = (b + xⁿ)/(1 + xⁿ)` (activation) or `1/(1 + xⁿ)` (repression) |
| Phenome | growth rate μ emerges from ribosome flux | `μ = (v_tl·Σshare − Σ δp·p) / P_total` |

The architecture follows the *resource-allocation* view of the cell. Ribosomes are limited, so
expressing one protein takes capacity from every other (Scott et al. 2010; Weiße et al. 2015).
That is why over-expression has a cost, the **expression burden**.

### The 16 genes

| Gene | Real-world analogue | Function | Regulated by |
|---|---|---|---|
| *litR* | LitR / phytochrome signalling | light-activated transcription factor | – |
| *ntrR* | NtrC / PhoB | nutrient-starvation transcription factor | itself (−, negative autoregulation) |
| *crp* | CRP–cAMP | active when sugar is low | – |
| *relA* | RelA, the (p)ppGpp alarmone | active when amino acids are low (stringent response) | – |
| *oxyR* | OxyR | senses reactive oxygen species (ROS) | itself (−) |
| *lhcA* | LHCII antenna | captures light | LitR (+) |
| *rbcL* | RuBisCO | fixes CO₂ into sugar | LitR (+) |
| *gapA* | GAPDH | respiration: sugar → ATP | constitutive |
| *amtB* | AmtB transporter | imports nutrients | NtrR (+) |
| *glnA* | glutamine synthetase | amino-acid synthesis | RelA (+) |
| *rpsL* | ribosomal protein S12 | translation capacity (**essential**) | RelA (−) |
| *accA* | acetyl-CoA carboxylase | stores sugar as lipid | CRP (−) |
| *lipA* | lipase | mobilises lipid | CRP (+) |
| *sodA* | superoxide dismutase | detoxifies ROS | OxyR (+) |
| *fliC* | flagellin / dynein | swimming (costs ATP) | CRP (+) |
| *ctsB* | cathepsin B | digests engulfed food | CRP (+) |

Classic control mechanisms are built in. Amino-acid synthesis has **end-product feedback
inhibition**, nutrient import is throttled when the internal pool is full, sugar inhibits both
carbon fixation and lipolysis (**no futile cycles**), and photons that cannot be used for fixation
become ROS (**photo-inhibition**).

## 2. What you can change

| Tool | Biology | Example |
|---|---|---|
| ✂ **KO** | gene deletion (knock-out) | ΔsodA |
| **prom** slider | promoter engineering, over- or under-expression (log scale ×0.125 to ×10) | fliC↑8 |
| **RNAi** slider | mRNA knock-down (shorter mRNA half-life) | crp(RNAi) |
| **promoter sites** | *cis*-regulatory mutation: delete a transcription-factor binding site | sodA ΔoxyR-site |
| 🧬 **DNA editor** | point mutations, insertions and deletions in the coding sequence | amtB p.Lys4Ter |
| **Perturbation** | night, high light, starvation, feast, oxidative burst, three drugs (dose slider) | chloramphenicol-like |
| **Environment** | light, nutrients, food, temperature (Q10 = 2) | 30 °C |

In the DNA editor, clicking a base mutates it (A→C→G→T), **Shift-click** deletes it and
**Alt-click** duplicates it. The editor translates the sequence live with the standard genetic
code. The model then classifies each change in HGVS notation (den Dunnen et al. 2016):

| Change | Example | Effect in the model |
|---|---|---|
| synonymous (silent) | `c.13A>C p.Arg5=` | none |
| missense, surface | `p.Ala12Val` | nearly neutral |
| missense, buried core | `p.Leu20Pro` | protein less stable (degraded faster) |
| missense, active site | `p.His31Arg` | activity ×0.35 if the chemistry is similar, ×0.02 if not |
| nonsense | `p.Lys4Ter` | truncated protein, no function if the stop falls before the active site |
| frameshift | `c.31del p.Gly11fs` | garbled protein, no function |
| start-loss | `p.Met1?` | no protein is made |

## 3. Reading the results

- **Pipeline header**: how many features changed at least two-fold at each layer, plus growth and viability.
- **Network map**: every gene and metabolite coloured by log₂ fold change (red up, blue down).
  Green arrows activate, red bars repress, and grey lines are metabolic fluxes (width = rate).
- **Omics tab**: log₂ fold change (edited ÷ wild type) for the transcriptome, proteome,
  metabolome and fluxome. Hover for absolute values.
- **Time course tab**: the response to the perturbation (dashed = wild type, solid = edited).
- **Phenotype & ecology tab**: whole-cell traits, and the six multipliers that carry the
  phenotype into the dish: photosynthesis, digestion, swimming, storage, growth speed and
  sensitivity to bright light.
- **⤓ CSV** exports every table and time series for analysis in R, Python or a spreadsheet.

## 4. From genotype to fitness: competition assays

**Release into the dish** introduces the edited strain together with the same number of
*unmodified controls* of the same organism. This is the competition assay of experimental
evolution (Lenski et al. 1991). Engineered organisms glow pink and controls cyan (choose
*colour: engineered strain*). Their descendants inherit the strain. The Gene Lab plots both
populations and estimates the **selection coefficient** per day:

```
s ≈ [ ln(N_edited(t)/N_edited(0)) − ln(N_control(t)/N_control(0)) ] / t
```

A mutation can look harmful in the cell and still win in the ecosystem, or the reverse.
Faster swimming, for example, can outweigh slower growth. This is the whole point of systems
biology: **phenotype and fitness emerge from the system, not from a single gene.**

## 5. Classroom exercises

Each exercise is a built-in preset (the **Experiment** menu) or takes a minute to set up.

1. **Essential genes**: knock out *rpsL*. Why does every protein disappear? Then knock out *fliC*. Why does nothing much happen?
2. **Silent versus nonsense**: in the DNA editor, find a synonymous change and a nonsense change in *sodA*. Compare all four omics layers.
3. **The transcriptome lies**: run *amtB nonsense* under starvation. Why does the *amtB* mRNA go **up** while uptake collapses? (Hint: feedback through NtrR. Compare Vogel & Marcotte 2012 on mRNA–protein discordance.)
4. **No free lunch**: raise the *fliC* promoter step by step and plot growth. Where does the burden come from? (Ribosome allocation.)
5. **Stringent response**: compare the wild type and ΔrelA during starvation, watching amino acids and *rpsL* mRNA in the time course.
6. ***cis* versus *trans***: compare deleting the OxyR site in the *sodA* promoter (*cis*) with knocking out *oxyR* (*trans*) under high light. Which other genes change in each case?
7. **Pharmacology**: apply the translation-inhibitor drug at doses 0, 1, 3, 10 and 20, then estimate the IC₅₀ for growth. Does ΔsodA change the effect of the ROS-generating drug?
8. **Metabolic engineering**: design an "oil strain" with more lipid but the smallest growth penalty. Release it. Does it survive in the dish?
9. **Temperature**: repeat any experiment at 10 °C and 30 °C. Which layers respond?

## 6. For researchers

- `lifesynth.vcell` is a pure-Python module. Import it in a notebook, sweep parameters and
  call `vcell.simulate(edits, env, perturbation)` or `vcell.ecology(edits)`.
- The REST API exposes the same calls: `POST /api/vcell/simulate` and `POST /api/vcell/release`.
- Released strains are stored in snapshots, so competition experiments are reproducible.
- Ideas for contributions: SBML export and import, gene regulatory networks that evolve in the
  dish, user-defined genes, fitting parameters to real *Chlamydomonas* or *E. coli* data, and
  stochastic gene expression (noise).

## References

- Scott M, Gunderson CW, Mateescu EM, Zhang Z, Hwa T (2010). Interdependence of cell growth and gene expression: origins and consequences. *Science* 330:1099–1102.
- Weiße AY, Oyarzún DA, Danos V, Swain PS (2015). Mechanistic links between cellular trade-offs, gene expression, and growth. *PNAS* 112:E1038–E1047.
- Karr JR, et al. (2012). A whole-cell computational model predicts phenotype from genotype. *Cell* 150:389–401.
- Alon U (2007). Network motifs: theory and experimental approaches. *Nat Rev Genet* 8:450–461.
- Rosenfeld N, Elowitz MB, Alon U (2002). Negative autoregulation speeds the response times of transcription networks. *J Mol Biol* 323:785–793.
- Potrykus K, Cashel M (2008). (p)ppGpp: still magical? *Annu Rev Microbiol* 62:35–51.
- Görke B, Stülke J (2008). Carbon catabolite repression in bacteria. *Nat Rev Microbiol* 6:613–624.
- Imlay JA (2008). Cellular defenses against superoxide and hydrogen peroxide. *Annu Rev Biochem* 77:755–776.
- Ceroni F, et al. (2015). Quantifying cellular capacity identifies gene expression designs with reduced burden. *Nat Methods* 12:415–418.
- Vogel C, Marcotte EM (2012). Insights into the regulation of protein abundance from proteomic and transcriptomic analyses. *Nat Rev Genet* 13:227–232.
- den Dunnen JT, et al. (2016). HGVS recommendations for the description of sequence variants: 2016 update. *Hum Mutat* 37:564–569.
- Lenski RE, Rose MR, Simpson SC, Tadler SC (1991). Long-term experimental evolution in *Escherichia coli*. I. Adaptation and divergence during 2,000 generations. *Am Nat* 138:1315–1341.
