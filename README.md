<div align="center">

# 🧫 Lifesynth Cell

**An open, biology-grounded artificial-life laboratory.**
Watch single-celled ancestors evolve into multicellular organisms, in 3D, in your browser.

**[▶ Try it in your browser](https://vishalbhoir18.github.io/lifesynth-cell/)** (nothing to install)

[![CI](https://github.com/vishalbhoir18/lifesynth-cell/actions/workflows/ci.yml/badge.svg)](https://github.com/vishalbhoir18/lifesynth-cell/actions/workflows/ci.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24680214.svg)](https://doi.org/10.5281/zenodo.24680214)
[![License: MIT](https://img.shields.io/badge/code-MIT-4fd1c5.svg)](LICENSE)
[![Assets: CC BY 4.0](https://img.shields.io/badge/models-CC%20BY%204.0-5fd16b.svg)](LICENSE-ASSETS.md)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Three.js](https://img.shields.io/badge/three.js-r170-black)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-ff6fa3.svg)](CONTRIBUTING.md)

![The six founding archetypes, modelled in Blender and assembled from the simulation's own body-plan genes](docs/images/archetypes.png)

</div>

## What is this?

Lifesynth Cell is a virtual petri dish. It draws on three classics of artificial life:

| Inspiration | What we borrow | What we add |
|---|---|---|
| **[The Bibites](https://thebibites.itch.io/the-bibites)** | Evolving neural brains, heritable traits, conserved biomass | Bodies made of *cells*, developed from a body-plan genome |
| **Emergent multicellularity sims** | Daughter cells that stay attached, so colonies form | Seven differentiated cell types and division of labour, grounded in snowflake-yeast and *Volvox* research |
| **[Game of Life](https://en.wikipedia.org/wiki/Conway%27s_Game_of_Life) / [Lenia](https://arxiv.org/abs/1812.05433)** | Self-organisation from local rules | A built-in CA Lab next to the ecosystem |

Every rule in the dish maps to an **established principle of biology**: Kleiber's law, Michaelis–Menten uptake, Q10, Gompertz ageing, low-Reynolds-number swimming, closed nutrient cycles, predator–prey dynamics, speciation and more. See **[docs/biology.md](docs/biology.md)**.

The **science runs in a Python backend**. The **organisms are modelled in Blender** and rendered by a **Three.js frontend**, so anyone can see what the principles produce.

![The seven cell types](docs/images/cell_types.png)

## Highlights

- 🧬 **Genomes with three chromosomes**: physiological traits, a developmental body plan (up to 12 cells on a hex lattice), and recurrent-neural-network brains. Mutation rate is itself a gene.
- 🔬 **Multicellularity evolves**. Start from a single undifferentiated *LUCA* cell (`--preset primordial`) and watch photosynthetic unicells, then 2-, 3- and 4-celled colonies appear and get scientific names.
- 🌿 **A real food web**: algae, phototrophic colonies, grazers, mixotrophs and predators, with boom–bust cycles, a size refuge from predation and decomposition.
- ♻️ **Matter is conserved** to 10⁻⁸ (a unit test enforces it), and light is the only energy that enters. Matter cycles; energy flows.
- 🌳 **Live phylogeny, an evolution log and analytics**: trophic structure, biodiversity, where the matter sits, and cell-type composition.
- 🔍 **An organism inspector** shows the genome, a body-plan diagram and a *live* brain with all 27 senses and 5 behaviours.
- 🧭 **Built for first-time visitors**: a welcome screen and guided tours, a live narrator that explains the
  dish in plain words, hover cards, a legend, tooltips on every control, milestone notifications and
  optional tips. Press **H** for help or **?** for shortcuts.
- 🧬 **Gene Lab (systems biology)**: edit a virtual cell's genome (knock-outs, promoter tuning, RNAi,
  *cis*-regulatory sites, point mutations in real codons) and follow the effect through the
  **genome → transcriptome → proteome → metabolome → phenome**. Then release the strain into the
  dish for a competition assay. See [docs/systems-biology.md](docs/systems-biology.md).
- 🧪 **Reproducible science**: seeds, TOML experiment files, headless runs that write CSV/JSON, and pickle-free snapshots that resume **bit-identically**.
- 🌐 **Runs anywhere**: one shared world on a server, where every visitor watches and can perturb
  the same dish, or the identical Python engine **inside the browser** (Pyodide) with no install.
- 🧩 **CA Lab**: Lenia's *Orbium* glider and Conway's Game of Life, rendered as a 3D height field.

## Quick start

**Zero install:** open the live demo at <https://vishalbhoir18.github.io/lifesynth-cell/>. With no
server to talk to, the page starts the *same Python engine* in your browser via
[Pyodide](https://pyodide.org) (WebAssembly). It downloads about 30 MB the first time and is cached
after that. A recorded run plays while it loads, and the engine then runs at about 30 ticks per
second. You can also add `?engine=browser` to any deployment.

**Full install** (bigger worlds, shared live server, headless experiments):

```bash
git clone https://github.com/vishalbhoir18/lifesynth-cell.git
cd lifesynth-cell

# 1. the simulation engine and server (Python 3.10+)
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -e "backend[dev]"

# 2. the 3D frontend (Node 18+)
npm --prefix frontend install
npm --prefix frontend run build

# 3. run it
lifesynth serve                    # then open http://localhost:8000
```

**Frontend development** with hot reload: run `lifesynth serve` and `npm --prefix frontend run dev`, then open
<http://localhost:5173>. Vite proxies `/api` and `/ws` to the backend.

**Headless experiments** (no browser needed):

```bash
lifesynth run --preset primordial --ticks 60000 --out runs/primordial
lifesynth run --config experiments/size_refuge_off.toml --out runs/no_refuge
lifesynth bench
```

**Docker** (for a public demo server):

```bash
docker build -t lifesynth .
docker run -p 8000:8000 lifesynth                       # interactive
docker run -p 8000:8000 -e LIFESYNTH_READONLY=1 lifesynth # visitors can watch but not change the world
```

## How it works

```mermaid
flowchart LR
    subgraph Blender["Blender (offline)"]
        BM["blender/build_models.py<br/>procedural cell models"]
    end
    subgraph Backend["Python backend: lifesynth"]
        W["world.py<br/>sense → think → act → metabolise<br/>→ develop → reproduce → evolve"]
        L["lenia.py<br/>Lenia + Game of Life"]
        A["api.py"]
        S["server.py<br/>FastAPI + sim thread"]
        W --> A --> S
        L --> S
    end
    subgraph Browser["Browser: Three.js"]
        R["instanced 3D renderer<br/>membrane + flagellum shaders"]
        U["charts · inspector · phylogeny · CA lab"]
    end
    BM -- ".glb models" --> R
    S -- "WebSocket: binary frames, 20 Hz" --> R
    S -- "REST /api" --> U
```

- The **world** steps on its own thread at a target tick rate. Requests from the web are queued and run *between* ticks, so the world never needs locks.
- **Frames** are a compact binary format (organisms, cells, food and low-resolution chemical fields). The browser interpolates them to 60 fps.
- **Models**: `blender/build_models.py` builds each cell type procedurally and exports glTF. The frontend bakes materials into vertex colours, so each cell type is one instanced draw call.

More detail is in [docs/architecture.md](docs/architecture.md).

## The biology, briefly

| Property of life | In the simulation | Grounding |
|---|---|---|
| Cellular organisation | Bodies develop from a zygote; daughter cells stay attached | Ratcliff et al. 2012/2015 (snowflake yeast) |
| Division of labour | Specialist cells beat the generalist protocyte | Kirk 2005; Michod 2007 (volvocine algae) |
| Metabolism | `k·M^0.75·Q10^((T−20)/10)` | Kleiber 1932; West et al. 1997 |
| Energy capture | `rate·light·N/(K+N)` with self-shading | Michaelis–Menten; Monod; Lambert–Beer |
| Homeostasis | Energy reserve and tissue health, repair costs energy | Cannon 1932 |
| Growth & development | Cell-by-cell development along the body-plan genes | — |
| Reproduction | Fission with an evolvable endowment, plus sexual recombination | r/K life-history theory |
| Heredity & evolution | Point mutation, gene duplication/deletion, evolvable mutation rate | Ohno 1970; Lenski et al. 2003 |
| Response to stimuli | Chemotaxis, phototaxis, eyespots, kin recognition via RNN brains | Berg 2004; Hamilton 1964 |
| Ecology | Food web, digestive trade-offs, predator–prey cycles, size refuge | Lotka–Volterra; Gause 1934; Boraas et al. 1998 |
| Ageing | Gompertz–Makeham hazard, disposable-soma trade-off | Gompertz 1825; Kirkwood 1977 |
| Speciation | Genetic-distance species, mate compatibility, phylogeny | Mayr 1942 |
| Gene expression & regulation (Gene Lab) | 16-gene virtual cell: transcription, ribosome-limited translation, Michaelis–Menten metabolism, five transcription factors | Scott et al. 2010; Weiße et al. 2015; Alon 2007 |

The research behind these choices, and how they compare with The Bibites, multicellularity simulators and Lenia, is in **[docs/research.md](docs/research.md)**.

## Contribute

This project is meant to be **built in public by biologists, programmers, 3D artists and educators together**. Some ways in:

| You are… | Start here |
|---|---|
| 🧑‍🔬 a biologist | Propose a mechanism with the **Biology proposal** issue template, or challenge an assumption in [docs/biology.md](docs/biology.md) |
| 🐍 a Python developer | Engine features, performance (vectorisation, GPU), new sensors, tests: `backend/` |
| 🎨 a 3D artist | New or better cell models in `blender/build_models.py` (see [blender/README.md](blender/README.md)) |
| 🌐 a web developer | Visualisation, UI, accessibility, the in-browser (Pyodide) build: `frontend/` |
| 📊 a researcher or student | Run and share experiments in `experiments/`, and report results with the **Experiment report** template |
| 🧑‍🏫 an educator | Lesson plans, translations, guided tours of the dish |

**Start coding in your browser:** this button opens a ready-made development environment with everything
installed (GitHub Codespaces).

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/vishalbhoir18/lifesynth-cell?quickstart=1)

Every kind of contribution is credited, and contributors whose work goes into a release become authors of its
Zenodo DOI. Read **[CONTRIBUTING.md](CONTRIBUTING.md)** (it has a first pull request in 15 minutes and a path for
biologists who don't code), **[GOVERNANCE.md](GOVERNANCE.md)** and the **[Code of Conduct](CODE_OF_CONDUCT.md)**.
Plans live in **[ROADMAP.md](ROADMAP.md)**.

## Cite

If Lifesynth Cell helps your research or teaching, please cite it ([CITATION.cff](CITATION.cff), or
**Cite this repository** at the top of the GitHub page). Every release is archived on Zenodo:

- To cite Lifesynth Cell in general, use the all-versions DOI
  [10.5281/zenodo.24680214](https://doi.org/10.5281/zenodo.24680214), which always resolves to the latest release.
- To record the exact version you used, for example in a methods section, cite that release's own DOI from its
  Zenodo page. For v0.1.0:

  > Bhoir, V. (2026). *Lifesynth Cell: an open, biology-grounded artificial-life laboratory* (Version 0.1.0)
  > [Computer software]. Zenodo. <https://doi.org/10.5281/zenodo.24680215>

## License

Code: [MIT](LICENSE). Blender models, renders and other media: [CC BY 4.0](LICENSE-ASSETS.md).
