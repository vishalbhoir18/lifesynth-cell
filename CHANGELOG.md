# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Timeline rewind and fork: both engines keep a bounded snapshot history
  (every 120 ticks, up to 90 snapshots). The settings drawer can rewind to
  a snapshot, fork it under a new seed, or export the recorded history as
  JSON. Rewinding replays exactly because snapshots include generator state.
- Contributor setup: a dev container for GitHub Codespaces, pre-commit hooks that run CI's Ruff check,
  `CODEOWNERS`, `GOVERNANCE.md` (how decisions are made, a science advisory group, what a biology change
  must include, and credit as release authors in `CITATION.cff`), and a reworked `CONTRIBUTING.md` with a
  first pull request in 15 minutes and paths for biologists who don't code and for teachers.
- A structured Biology proposal form: mechanism, equation, parameters with values, units and sources,
  expected pattern or validation test, and references.

### Changed
- Web app start-up: a first visit opens the welcome at once. With no server (as on GitHub Pages) the
  in-browser engine starts by itself and shows its download as a progress bar by stage. A short
  recording of the real engine plays in the dish until it is ready; `frontend/scripts/record_preview.py`
  regenerates it. The old "no server" start screen is gone.
- The top tabs show text labels down to 961px wide. Stat tiles use thousands separators and one decimal
  for cells per body, their tooltips give units, and chart axes use round steps.

## [0.1.0] - 2026-11-30
First public release.

### Added
- Simulation engine (`lifesynth`): closed nutrient cycle, light with day/night and drifting patches,
  diffusion, seven cell types, body-plan development, recurrent neural brains, feeding, predation with
  a size refuge, spines, Kleiber/Q10 metabolism, Gompertz–Makeham ageing, asexual and sexual
  reproduction, mutation with evolvable rates, gene duplication, speciation with binomial names, phylogeny.
- World presets: `ecosystem`, `primordial` (LUCA only), `predator_prey`.
- CA Lab: Lenia (*Orbium*) and Conway's Game of Life.
- **Gene Lab**: an interactive systems-biology virtual cell (`lifesynth.vcell`).
  - 16 genes with real-world analogues and 5 transcription factors (light, nutrients, carbon, ppGpp, ROS).
  - Ribosome-limited proteome allocation and Michaelis–Menten metabolism with feedback inhibition.
  - Edits: knock-outs, promoter tuning, RNAi, *cis*-regulatory site deletion, and codon-level DNA editing with
    HGVS-style mutation reports (silent, missense, nonsense, frameshift, start-loss).
  - Perturbations, including three drugs with a dose slider.
  - Transcriptome, proteome, metabolome and fluxome log₂ fold changes; time courses; CSV export;
    13 classroom presets.
- Engineered strains can be released into the dish with unmodified controls (competition assay). Their
  molecular phenotype becomes organism physiology through six inherited multipliers, and the strain is tracked
  in history, snapshots, the inspector and a *colour: engineered strain* mode.
- FastAPI server with WebSocket binary streaming, REST API, read-only mode and snapshots.
- CLI: `lifesynth serve | run | bench | export-archetypes`.
- Blender procedural model pipeline (7 cell types, algae, detritus, petri dish) and preview renders.
- Three.js observatory: instanced cells with membrane and flagellum shaders, nutrient, light and
  pheromone fields, charts, inspector with a live brain, phylogeny, evolution log, CA Lab, Biology tab.
- In-browser mode: the same Python engine runs in a Web Worker via Pyodide (`?engine=browser`, or
  automatically offered when no server is reachable, e.g. on GitHub Pages).
- **User experience**:
  - a first-visit welcome screen with five starting paths;
  - guided tours of the dish (10 steps) and the Gene Lab (9 steps);
  - a live plain-language narrator ("What's happening now");
  - hover cards that identify organisms and food;
  - a collapsible legend;
  - tooltips on every control and chart;
  - milestone notifications (new species, extinctions, records);
  - seven contextual tips that can be switched off;
  - a help menu and keyboard guide (1–5, Space, T, F, H, ?);
  - a Gene Lab four-step workflow guide and a layer-by-layer "What happened?" explanation;
  - a consistent SVG icon set, focus outlines and reduced-motion support.
- `docs/systems-biology.md`: model description, classroom exercises and references.
- Tests (41), CI, GitHub Pages workflow, Docker image, community docs.

[Unreleased]: https://github.com/vishalbhoir18/lifesynth-cell/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/vishalbhoir18/lifesynth-cell/releases/tag/v0.1.0
