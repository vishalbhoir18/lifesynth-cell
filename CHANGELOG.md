# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- **Colour-blind-safe colours**: chart and legend series use the Okabe-Ito palette
  (Wong 2011) with a hatch pattern and shape symbol per series, cell-type colours
  follow the same palette, and the energy colour mode uses the viridis scale
  (dark purple = starving, bright yellow = well fed) instead of red-to-green, so
  no information is shown by colour alone (WCAG 2.2, 1.4.1).

## [0.2.0] - 2026-12-27
Phase 1: biology fixes that a reviewer would catch, a faster first minute in the web app, and an easier path
for contributors. Settings that reproduce v0.1.0 exactly are in `config.LEGACY_V0_1`, and snapshots saved by
v0.1 load with them.

### Added
- **Food vacuoles and handling time**: everything eaten is digested into the reserve at a limited rate
  (`digestion_rate`), and an organism with full vacuoles (`gut_capacity`) stops feeding and attacking until it
  has digested. Predators therefore have a saturating (Holling type II) functional response.
- **Engulfment**: a phagocyte can swallow touching prey whole if it weighs no more than one of its cells
  (`engulf_ratio`) and has no spines; the whole prey is assimilated and no corpse is left. A colony is
  therefore a refuge from small engulfers (Boraas et al. 1998).
- A single-celled engulfer archetype (*Phagomonas vorax*, modelled on *Ochromonas*) and a `phagotrophy`
  preset that pairs it with the ancestral protist.
- **Saturating light response with photoinhibition** for photocytes and algae (`light_saturation`,
  `photoinhibition`; Jassby & Platt 1976; Platt et al. 1980).
- **A neutral 64-nucleotide DNA barcode** in every genome, inherited from one parent and mutating at a fixed
  `barcode_mutation_rate` (a molecular clock). Organisms record both parents (`parent2`).
- **Tree exports**: the species tree as Newick or in the ALife phylogeny standard, and the living population with
  barcodes (`GET /api/export/{newick|alife|population}`, buttons in the Phylogeny panel, and `phylogeny.csv`,
  `tree.nwk` and `population.csv` from `lifesynth run`). `lifesynth run --genealogy` records every organism born.
- **Evidence labels**: every parameter now has a unit, an evidence label (validated, plausible or placeholder)
  and a source, shown in the settings panel. `lifesynth params` prints them as a table.
- `docs/odd.md`: the model described in the standard ODD protocol, with a parameter table generated from the code.
- A `births_blocked` count in the statistics: reproduction attempts refused because the population is at
  `max_organisms`, so analyses can tell when that computational guard, rather than biology, limits growth.
- `experiments/size_refuge_on.toml`, the control for `size_refuge_off.toml`, and `experiments/phagotrophy.toml`.
- `experiments/legacy_v0_1.toml`: the v0.1.0 rules, to reproduce older runs exactly.
- The organism inspector shows both parents, the barcode and the food being digested.
- Contributor setup: a dev container for GitHub Codespaces, pre-commit hooks that run CI's Ruff check,
  `CODEOWNERS`, `GOVERNANCE.md` (how decisions are made, a science advisory group, what a biology change
  must include, and credit as release authors in `CITATION.cff`), and a reworked `CONTRIBUTING.md` with a
  first pull request in 15 minutes and paths for biologists who don't code and for teachers.
- A structured Biology proposal form: mechanism, equation, parameters with values, units and sources,
  expected pattern or validation test, and references.
- A contributor roadmap in the README: priorities in three phases, and a starter task for each role
  (biologist, developer, 3D artist, educator).
- Tooltips on touch screens. A long press on anything with a tooltip shows it without pressing it, and a
  tap on something that does nothing else when tapped (a stat tile, a label, an ⓘ button) shows its
  tooltip. A tap anywhere, or on the tooltip, hides it.

### Changed
- **Metabolic scaling**: the default `kleiber_exponent` is now 1, so every cell pays its own upkeep, as in
  protists (DeLong et al. 2010). The ¾ power of Kleiber's law gave colonies a free economy of scale.
- **Swimming is overdamped** (`low_reynolds`): velocity follows thrust at once and stops when thrust stops.
- **Gene Lab → dish**: the "growth" multiplier, which only shortened timers and had no measurable effect in the
  dish, is replaced by an **upkeep** multiplier on basal cost: the part of a growth change that the cell's income
  does not explain. A strain that grows at half speed on the same income pays double upkeep.
- Kills are credited only to an attacker whose bite landed within about 20 ticks of the death, or to the engulfer.
- Honest names: the founder formerly called LUCA is the **ancestral protist** (it photosynthesises and engulfs
  food); asexual reproduction is **budding**; the Gene Lab is a **coarse-grained resource-allocation model**, not
  a whole-cell model, and its gene sequences are labelled as randomly generated placeholders.
- `lifesynth run` writes `history.csv` as it goes, so runs of any length keep their whole time series (the
  in-memory history keeps only the latest 4,000 samples).
- Snapshot format version 2 (barcode, second parent, food vacuoles, upkeep multiplier). Version 1 snapshots still
  load.
- Web app start-up: a first visit opens the welcome at once. With no server (as on GitHub Pages) the
  in-browser engine starts by itself and shows its download as a progress bar by stage. A short
  recording of the real engine plays in the dish until it is ready; `frontend/scripts/record_preview.py`
  regenerates it. The old "no server" start screen is gone.
- The top tabs show text labels down to 961px wide. Stat tiles use thousands separators and one decimal
  for cells per body, their tooltips give units, and chart axes use round steps.
- The top bar fits on phones. At 690px wide and below it takes two rows (the tabs and engine status,
  then the day and the time controls), so play, step, speed, settings and help are no longer cut off.
  The settings drawer fits narrow screens too.
- The dish toolbar and the organism inspector fit on phones. At 690px wide and below the toolbar is one
  row that you swipe sideways, instead of up to six rows over the dish, and the inspector is a sheet
  along the bottom of the screen, with the organism's name, follow and close buttons always in view.
  The sheet gets shorter while the camera follows an organism, so the organism stays in sight.
- The CA Lab bar fits on phones. At 690px wide and below it is in rows: the rule and the pattern; reset,
  play and speed; the two Lenia sliders side by side, with longer tracks; then the status line. On a
  375px phone it takes 4 rows instead of 5 (6 at 320px). Pop-ups now open below the bar, not on top of it.
- The Gene Lab fits on phones. At 690px wide and below it is one column that scrolls as a single page.
  Before, its three panels were squeezed into a strip about 22px high, the middle one 22px wide, so its text
  spilled out, and the narrowest phones scrolled sideways. The layer boxes now sit two or three to a row, the
  sliders stretch to the width, the omics bars and time-course charts use the full width, and the network's
  labels are larger. The DNA editor opens where you are, not out of sight at the top of the lab. The first
  step and the start of the story no longer say that the genes are on the left.
- The frontend builds with Vite 8 (was 6), and CI uploads artifacts with `actions/upload-artifact` v7.

### Fixed
- **Mating no longer stops in a full dish.** At the population cap, budding parents took every free place
  before mated pairs got any, so sexual reproduction vanished once the dish was full. Budding parents and mated
  pairs now compete for the free places at random (`fair_birth_slots`; off in `config.LEGACY_V0_1`). Runs that
  never reach the cap are unchanged, and `fair_birth_slots = false` reproduces earlier Phase 1 runs exactly.
- **Re-seeding is visible.** `auto_reseed` acts as soon as fewer than 5 organisms are left, not only after an
  extinction as its description said. The description now says so, and each re-seed is counted in the
  statistics (`reseeds` in `history.csv`).
- `attack_rate` and `engulf_ratio` now say that they are independent: a dish without predation needs both at 0.
- `michaelis_k` is labelled *plausible*, not *validated*: the validation study tests Monod growth in the Gene
  Lab cell, not nutrient uptake in the dish.
- `experiments/phagotrophy.toml` names a clean control (`size_refuge_on.toml`); `primordial.toml` also raises
  the mutation rate.
- The biology notes quote Hansen, Bjørnsen & Hansen (1994) correctly: protists' optimal prey are 1:1 to 8:1
  smaller by length, not "up to about their own size".
- The biology notes no longer say that, with metabolic exponent 1, multicellularity still evolves "though less
  often". Colonies arise, but they stay a minority unless engulfers are common.
- The dish toolbar no longer collapses when the organism inspector opens on screens 691 to 1199px wide. It
  used to shrink into a narrow column whose controls slid under the inspector. Now the toolbar stays as it is
  and the inspector opens below it.
- On iPhones, tapping a drop-down list or a number field no longer zooms the page in. Safari zooms into form
  fields smaller than 16px, and the app's were 13px, so the panels were cut off until you pinched back out. On
  touch screens they are now 16px. Where a list is then too wide for its panel, it moves below its caption or
  shrinks to fit; this also stops the Gene Lab's experiment list from running off narrow screens.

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

[Unreleased]: https://github.com/vishalbhoir18/lifesynth-cell/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/vishalbhoir18/lifesynth-cell/releases/tag/v0.2.0
[0.1.0]: https://github.com/vishalbhoir18/lifesynth-cell/releases/tag/v0.1.0
