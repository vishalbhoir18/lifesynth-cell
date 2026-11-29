# Research notes: inspirations, analysis and design decisions

These notes analyse the three families of artificial-life systems that inspired Lifesynth Cell, the
biology they leave out, and how this project closes those gaps. The open questions at the end are
good first research contributions.

## 1. The Bibites

*An evolution sandbox by Léo Caussan (since 2016, Unity).*

**What it does well**

- Agents ("bibites") have **heritable genes**: size, colour, diet, view angle and radius, and later
  organ allocation. Their **brains evolve in both weights and topology**, and new connections arise
  by mutation ([fan wiki](https://the-bibites.fandom.com/wiki/Bibites)).
- **Biomass is conserved**. Plants, meat and bibites share one energy budget, so the population
  is limited by resources and not by a hard-coded cap
  ([v0.5 devlog](https://thebibites.itch.io/the-bibites/devlog/464605/the-bibites-050-modernity-and-progress)).
- From v0.6 bibites have **seven internal organs that compete for space**, and combat and
  locomotion are physics-based
  ([v0.6 devlog](https://thebibites.itch.io/the-bibites/devlog/809631/the-bibites-060-organs-and-science)).
- Herding, predation and efficient foraging emerge with no scripting.

**What it leaves out**

- A bibite is a single body plan with fixed geometry. **Cells, development and multicellularity
  are out of scope.**
- Energy is abstract. There is no explicit nutrient cycle, photosynthesis kinetics or temperature.
- It is closed source, so researchers cannot extend or audit the model.

**What we took**: evolvable brains with clear sensory inputs, heritable traits, and conservation of
matter as the main constraint on population size.

## 2. Emergent-multicellularity simulators

Projects such as [ALIEN](https://github.com/chrxh/alien) (a CUDA particle engine in which organisms are
networks of particles, GPL-3.0), Cell Lab, Biogenesis and many WebGL and Python experiments let
cells divide, adhere and drift in a fluid.

**What the biology says.** Laboratory evolution shows how multicellularity starts:

- When daughter cells fail to separate after division (for example, disrupting the transcription
  factor *ACE2* in yeast), the result is **clonal "snowflake" clusters**. These develop by
  deterministic rules, avoid genetic conflict and are pre-adapted for multicellular adaptation [1].
- Under settling selection, multicellularity evolves quickly and repeatedly. Cluster-level traits
  then appear, including **division of labour by apoptosis**, juvenile and adult stages, and
  single-cell bottlenecks [2].
- In a long-term experiment, snowflake yeast became **macroscopic** (about 2×10⁴ times larger)
  through biophysical adaptations such as elongated, entangled cells [3]. Clonal development
  shifted selection to the group level, whereas aggregative "floc" yeast stayed cell-level [4].
- In the **volvocine algae** a stepwise path leads from unicellular *Chlamydomonas* through
  *Gonium* and *Pandorina* to *Volvox*, which has full **germ–soma differentiation** [5].
  Differentiation evolved independently several times in the group [6].

**What we took**:

1. **Clonal development.** A body-plan genome tells each daughter cell where to stay attached and
   what to become. This is the snowflake route, made programmable.
2. **Seven differentiated cell types** and an **undifferentiated ancestor** that does everything
   poorly. Specialisation pays only when trade-offs are convex, as division-of-labour theory
   predicts [5].
3. **Size as a defence.** Predators are gape-limited, so predation can select for colonies. This
   follows the classic experiment in which a phagotrophic flagellate selected *Chlorella* to become
   colonial (Boraas et al. 1998).

## 3. Conway's Game of Life and Lenia

- **Game of Life** (Conway 1970) shows that a binary rule (B3/S23) supports gliders, guns and
  universal computation.
- **Lenia** (Chan 2019) makes space, time and state continuous. One convolution kernel and a
  Gaussian growth function produce **more than 400 "species" in 18 families** of self-organising
  patterns that move and look like microorganisms ([arXiv:1812.05433](https://arxiv.org/abs/1812.05433);
  *Complex Systems* 28(3):251–286, doi:10.25088/ComplexSystems.28.3.251).

**What we took**: a **CA Lab** next to the ecosystem. It runs the real *Orbium unicaudatus*
(verified to glide, with constant mass, in `tests/test_lenia.py`) and Life patterns (the Gosper gun
emits exactly one glider every 30 generations). It shows that self-organisation can come before
genes, metabolism and selection.

## 4. Synthesis: the design of Lifesynth Cell

| Property of life (textbook list) | Bibites | Multicellularity sims | Lenia / Life | **Lifesynth Cell** |
|---|---|---|---|---|
| Cellular organisation | ✗ | ✓ | ~ (patterns) | ✓ cells, bodies, colonies |
| Metabolism | ~ abstract | ~ | ✗ | ✓ Kleiber, Q10, Michaelis–Menten, self-shading |
| Homeostasis | ✓ | ~ | ✗ | ✓ energy and health, repair |
| Growth & development | ~ | ~ | ✗ | ✓ body-plan genes |
| Reproduction | ✓ | ✓ | ~ | ✓ fission and sex |
| Heredity & mutation | ✓ | ~ | ✗ | ✓ incl. evolvable mutation rate and gene duplication |
| Response to stimuli | ✓ | ~ | ✗ | ✓ 27 senses, RNN |
| Adaptation / evolution | ✓ | ✓ | ✗ | ✓ speciation and phylogeny |
| Matter conservation | ✓ | ✗ | ~ | ✓ tested to 10⁻⁸ |
| Open science | ✗ | varies | ✓ | ✓ MIT, reproducible runs, snapshots |

## 5. Open research questions (good first contributions)

1. **Does predation drive multicellularity in silico?** Compare `experiments/primordial.toml` with
   `experiments/size_refuge_off.toml` and measure the time to the first stable 3+-celled species.
2. **Germ–soma separation.** All cells currently share one genome and one reproductive fate. Add a
   germline cell type that alone can produce zygotes, and test Michod's fitness-decoupling theory.
3. **Aggregative multicellularity** (slime moulds, flocs). Allow unrelated organisms to adhere, then
   look for cheaters, as Pentz et al. found in yeast [4].
4. **Gene regulatory networks.** Replace the fixed body plan with a developmental GRN, so that
   cell fate depends on position and signals.
5. **Calibration.** Fit metabolic and growth parameters to real protist data (for example, doubling
   times of *Chlamydomonas*).
6. **Lenia meets ecology.** Let Lenia fields act as a chemical substrate that cells feed on.

## References

Papers found through the Consensus academic search:

1. [Origins of multicellular evolvability in snowflake yeast](https://consensus.app/papers/details/w:7f573450-e80d-45dd-bfdc-bbabd90c93ed/?utm_source=claude_desktop). Ratcliff et al., 2015, *Nature Communications*.
2. [Experimental Evolution of Multicellular Complexity in Saccharomyces cerevisiae](https://consensus.app/papers/details/w:5dad143b-e5b7-44e8-82fa-bea956332681/?utm_source=claude_desktop). Ratcliff et al., 2014, *BioScience*.
3. [De novo evolution of macroscopic multicellularity](https://consensus.app/papers/details/w:c300d4d1-6ffe-42f3-b8cc-3b46c3b793ab/?utm_source=claude_desktop). Bozdag et al., 2023, *Nature*.
4. [Evolutionary consequences of nascent multicellular life cycles](https://consensus.app/papers/details/w:ec5a0eb1-ccb9-4ec8-817e-7dd27b7a23ea/?utm_source=claude_desktop). Pentz et al., 2023, *eLife*.
5. [A twelve-step program for evolving multicellularity and a division of labor](https://consensus.app/papers/details/w:9fc55e87-531e-40a2-8cc1-483dbe5d9a5d/?utm_source=claude_desktop). Kirk, 2005, *BioEssays*.
6. [Phylotranscriptomics points to multiple independent origins of multicellularity and cellular differentiation in the volvocine algae](https://consensus.app/papers/details/w:58b1efd2-ca2f-46a3-894d-0b458d3587ed/?utm_source=claude_desktop). Lindsey et al., 2021, *BMC Biology*.
7. [Cellular packing, mechanical stress and the evolution of multicellularity](https://consensus.app/papers/details/w:cf685035-d120-4ee7-a23c-51eb80e37414/?utm_source=claude_desktop). Jacobeen et al., 2017, *Nature Physics*.
8. [Genome duplication in a long-term multicellularity evolution experiment](https://consensus.app/papers/details/w:49bb6376-eada-49cb-b2bf-f22651459c45/?utm_source=claude_desktop). Tong et al., 2025, *Nature*.

Further classics cited in the code and in [biology.md](biology.md): Kleiber 1932; West, Brown & Enquist 1997;
Michaelis & Menten 1913; Monod 1949; Purcell 1977; Gompertz 1825; Kirkwood 1977; Lotka 1925; Volterra 1926;
Gause 1934; Lindeman 1942; Hamilton 1964; Boraas, Seale & Boxhorn 1998; Michod 2007; Maynard Smith & Szathmáry
1995; Gardner 1970; Chan 2019.

Web sources: [The Bibites on itch.io](https://thebibites.itch.io/the-bibites) ·
[Bibites fan wiki](https://the-bibites.fandom.com/wiki/Bibites) ·
[ALIEN on GitHub](https://github.com/chrxh/alien) ·
[Lenia, arXiv:1812.05433](https://arxiv.org/abs/1812.05433) ·
[Complex Systems 28(3)](https://www.complex-systems.com/abstracts/v28_i03_a01/).
