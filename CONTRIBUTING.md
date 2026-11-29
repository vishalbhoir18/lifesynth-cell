# Contributing to Lifesynth Cell

Thank you for helping build a digital petri dish. This project needs **biologists, programmers, 3D
artists, educators and curious people** in equal measure. Every contribution below counts, and
none of them requires you to be an expert in all of it.

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

### 🧑‍🔬 Science: improve the biology
1. Read [docs/biology.md](docs/biology.md), which lists every assumption with its equation.
2. Open a **Biology proposal** issue: what is wrong or missing, the evidence (papers, data), and how
   you would model it. You don't need to write the code yourself.
3. Mechanisms that change dynamics should come with a **before/after experiment** (see below).

### 🐍 Engine (Python, `backend/`)
- Keep the tick **vectorised**: no per-organism Python loops in hot paths, except for rare events
  such as development and births.
- **Never break conservation of matter.** Every transfer must move biomass between pools.
  `pytest` will tell you.
- New parameters go in `WorldConfig` with a description, range and `live` flag. The UI picks
  them up automatically.

### 🎨 3D models (Blender, `blender/`)
- Models are **procedural Python** (`blender/build_models.py`), so changes are reviewable as text
  diffs and anyone can regenerate them. See [blender/README.md](blender/README.md) for conventions:
  unit radius, +X heading, and the `membrane` and `flagellum` naming rules.
- Run the build and include the regenerated `.glb` files and preview renders in your PR.

### 🌐 Frontend (Three.js, `frontend/`)
- Vanilla ES modules and Vite, with no framework. Keep each cell type to **one draw call** (instancing).
- Test with a few thousand cells. Performance is a feature.

### 📊 Experiments and results
1. Add a config to `experiments/` (TOML) with a comment stating the hypothesis.
2. Run it headless: `lifesynth run --config experiments/your_exp.toml --ticks 60000 --out runs/your_exp`.
3. Share plots and conclusions in an **Experiment report** issue or a Discussion. Interesting
   results can become a page in `docs/`.

### 🧑‍🏫 Education, docs and translations
Lesson plans, guided tours, glossary entries and translations of the in-app *Biology* tab are all
welcome.

## Development setup

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e "backend[dev]"
npm --prefix frontend install

lifesynth serve                     # terminal 1: backend on :8000
npm --prefix frontend run dev       # terminal 2: frontend on :5173 (proxies to :8000)
```

Before opening a pull request:

```bash
cd backend && ruff check . && pytest      # lint + tests (about 15 s)
npm --prefix frontend run build           # the frontend must build
```

Regenerate the Blender models (needs Blender 4.2+):

```bash
blender --background --factory-startup --python blender/build_models.py -- \
  --out frontend/public/models --blend blender/lifesynth_models.blend --render docs/images
```

## Pull requests

- One topic per PR. Link the issue it addresses.
- Describe the **biological rationale** for any change to dynamics.
- Add or update tests. Add a line to `CHANGELOG.md` under *Unreleased*.
- Screenshots or GIFs are very welcome for visual changes.
- A maintainer reviews within a few days. Be kind and specific, and assume good faith.

## Good first issues

Look for the `good first issue` and `help wanted` labels. Some evergreen ideas:

- Tune a parameter so a preset keeps more trophic levels alive for longer, and show the plots.
- Add a statistic (for example, mean brain connectivity) and chart it.
- Improve a cell model's detail without increasing its vertex count much.
- Translate the *Biology* tab.

## Governance

Decisions are made in the open on issues and Discussions. Maintainers merge PRs that keep tests
green and the biology defensible. Major model changes go through a **Biology proposal** first.
Regular contributors can become maintainers.
