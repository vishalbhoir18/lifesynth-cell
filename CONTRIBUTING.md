# Contributing to Lifesynth Cell

Thank you for helping build a digital petri dish. This project needs **biologists, teachers,
programmers, 3D artists and curious people** in equal measure. Every kind of contribution counts,
none of them requires you to be an expert in everything, and all of them are credited (see
[Getting credit](#getting-credit)).

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). How decisions are
made, and what a change to the biology must include, is in [GOVERNANCE.md](GOVERNANCE.md).

**Pick a path:**

- 🚀 [Your first pull request in 15 minutes](#your-first-pull-request-in-15-minutes), for anyone willing to try
- 🧑‍🔬 [For biologists who don't code](#for-biologists-who-dont-code)
- 🧑‍🏫 [For teachers](#for-teachers)
- 🛠️ [Development setup](#development-setup) and [area guides](#area-guides), for regular contributors

## Your first pull request in 15 minutes

All you need is a GitHub account and a web browser.

1. **Pick something small (2 minutes).** Browse the
   [good first issues](https://github.com/vishalbhoir18/lifesynth-cell/labels/good%20first%20issue)
   and comment "I'd like to work on this" on the one you choose, so that nobody else starts the same
   thing. Nothing appeals? Fixing a typo or an unclear sentence in the docs, or adding a missing unit
   or source to [docs/biology.md](docs/biology.md), is a real contribution too.
2. **Open a ready-made workspace (3–5 minutes, mostly waiting).**

   [![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/vishalbhoir18/lifesynth-cell?quickstart=1)

   GitHub builds a cloud computer with Python, Node, the engine, the frontend and the checks already
   installed, and opens VS Code in your browser. It uses your free monthly Codespaces hours, so stop
   it at [github.com/codespaces](https://github.com/codespaces) when you're done. For a change to a
   single text file you can skip this step: open the file on GitHub, click the pencil icon, and
   GitHub walks you through the rest.
3. **Make your change (5 minutes).** In the terminal, start a branch with
   `git switch -c fix-biology-typo`, then edit the files. To see the app, run `lifesynth serve` and
   open port 8000 from the **Ports** tab. For frontend work run `bash scripts/dev.sh` instead and use
   port 5173, which reloads as you edit.
4. **Check it (1 minute).** Run `pre-commit run --all-files`, then `cd backend && pytest -q` (about
   15 s). If you changed the frontend, also run `npm --prefix frontend run build`.
5. **Open the pull request (2 minutes).** Commit and push from the **Source Control** panel. If you
   can't write to this repository, Codespaces makes a fork for you and pushes there. Follow GitHub's
   prompt to create a pull request, fill in the template, and write "Closes #123" to link the issue.
   CI then runs on your pull request. For first-time contributors a maintainer may have to approve
   that run, so don't worry if it waits.

A maintainer replies within a few days. Questions are welcome at any step, on the issue or in
[Discussions](https://github.com/vishalbhoir18/lifesynth-cell/discussions).

## For biologists who don't code

The model is only as good as its biology, and you don't need to write code to improve it.

1. **Read the rules.** [docs/biology.md](docs/biology.md) states every assumption in the dish with
   its equation, parameter and source, and [docs/systems-biology.md](docs/systems-biology.md) does
   the same for the Gene Lab. You can try the dish at
   <https://vishalbhoir18.github.io/lifesynth-cell/> with nothing to install.
2. **Propose a change.** Open a
   [Biology proposal](https://github.com/vishalbhoir18/lifesynth-cell/issues/new?template=biology_proposal.yml).
   The form asks for the mechanism, the equation, parameter values with units and sources, the
   pattern you expect (how we would know it works) and references. Fill in what you can and leave
   the rest: a reviewer will help. Not sure an idea is worth a proposal? Ask in the *Biology ideas*
   category of Discussions first.
3. **What happens next.** A new proposal is labelled `needs biology review`, and someone with a
   biology background discusses it with you on the issue. Once the science is agreed, the label
   becomes `needs implementation`, and a programmer writes the code (or you do, with help). You'll
   be asked to check the pull request against the biology.
4. **Other ways to help without code:**
   - review open proposals labelled
     [`needs biology review`](https://github.com/vishalbhoir18/lifesynth-cell/labels/needs%20biology%20review);
   - check the parameter values in `docs/biology.md` against the literature, and point out where a
     value lacks a source or units;
   - design validation tests: "if this rule is right, this pattern should appear";
   - run experiments in the browser and report them with the
     [Experiment report](https://github.com/vishalbhoir18/lifesynth-cell/issues/new?template=experiment_report.yml)
     form;
   - correct the docs directly: open a file on GitHub, click the pencil icon, and GitHub turns your
     edit into a pull request;
   - join the [science advisory group](GOVERNANCE.md#science-advisory-group).

An accepted proposal, a review or a validation design is a contribution like any code, and it is
credited the same way.

## For teachers

- Use the browser version in class (nothing to install), then tell us what worked and what confused
  students in the *Teaching* category of Discussions. Classroom feedback shapes the interface.
- Write or test a lesson. Issues labelled
  [`education`](https://github.com/vishalbhoir18/lifesynth-cell/labels/education) need lesson plans,
  worksheets, glossary entries and guided tours. The Gene Lab already has classroom exercises in
  [docs/systems-biology.md](docs/systems-biology.md#5-classroom-exercises).
- Translate. Issues labelled
  [`translation`](https://github.com/vishalbhoir18/lifesynth-cell/labels/translation) bring the app
  and the docs to students in their own language.

## Development setup

### In the cloud or a container (recommended)

The [dev container](.devcontainer/devcontainer.json) sets up Python 3.12, Node 22, the engine with
its development tools, the frontend packages, a built frontend and pre-commit. Codespaces also
switches on the pre-commit git hook; in a local container, run `pre-commit install` to do the same.
The container keeps its Python environment and `node_modules` to itself, so a local `.venv` or
`frontend/node_modules` on your own computer is left alone.

- **GitHub Codespaces:** click the button above, or **Code → Codespaces → Create codespace** on GitHub.
- **On your own computer:** with Docker and the VS Code *Dev Containers* extension, open the
  repository and choose **Reopen in Container**.

In the container, `lifesynth serve` serves the last frontend build on port 8000, and
`bash scripts/dev.sh` runs the backend together with the Vite dev server (hot reload) on port 5173.

### On your own machine

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e "backend[dev]" pre-commit
pre-commit install                                    # check your files on every commit
npm --prefix frontend install

lifesynth serve                     # terminal 1: backend on :8000
npm --prefix frontend run dev       # terminal 2: frontend on :5173 (proxies to :8000)
```

`scripts/dev.sh` (macOS, Linux) and `scripts/dev.ps1` (Windows) start both servers at once.

### Before you open a pull request

```bash
pre-commit run --all-files                # Ruff with CI's settings, plus whitespace and file checks
cd backend && pytest -q                   # tests, including conservation of matter (about 15 s)
npm --prefix frontend run build           # the frontend must build
```

The Ruff hook runs the same `ruff check` as CI. CI doesn't run `ruff format`, so please don't
reformat code you aren't otherwise changing.

To regenerate the Blender models (needs Blender 4.2+):

```bash
blender --background --factory-startup --python blender/build_models.py -- \
  --out frontend/public/models --blend blender/lifesynth_models.blend --render docs/images
```

## Area guides

### 🧑‍🔬 Science: the biology
Changes to the model's rules must meet the [biology standard](GOVERNANCE.md#biology-changes): the
equation, parameter values with units and sources, a validation test, and references. Start with a
Biology proposal. Mechanisms that change dynamics also need a **before/after experiment**.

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
- Run the build and include the regenerated `.glb` files and preview renders in your pull request.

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

## Pull requests

- One topic per pull request. Link the issue it addresses.
- Describe the **biological rationale** for any change to dynamics.
- Add or update tests. Add a line to `CHANGELOG.md` under *Unreleased*.
- Screenshots or GIFs are very welcome for visual changes.
- A maintainer reviews within a few days. Be kind and specific, and assume good faith.

## Labels

| Label | Meaning |
|---|---|
| `good first issue` | Small and well described: a good place to start |
| `help wanted` | We would welcome a contribution here |
| `biology` | Mechanisms, equations and parameters of the model |
| `needs biology review` | Waiting for someone with biology training to check the science |
| `needs implementation` | The biology is agreed; waiting for someone to write the code |
| `experiment` | Running, analysing or reproducing experiments |
| `education` | Lessons, worksheets, guided tours and the glossary |
| `translation` | Bringing the app and the docs to other languages |
| `accessibility` | Making the app usable by everyone |

## Getting credit

Science, teaching, translation, art and reviews count as contributions, just as code does. We follow
the [all-contributors](https://allcontributors.org) convention, and before each release everyone
whose contribution is part of it is added to the authors in [`CITATION.cff`](CITATION.cff). That
makes them authors of the release's Zenodo DOI. Tell us how you'd like to be listed (name, ORCID iD,
affiliation) in your first issue or pull request. The details are in
[GOVERNANCE.md](GOVERNANCE.md#credit).
