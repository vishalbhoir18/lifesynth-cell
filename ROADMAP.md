# Roadmap

The roadmap is a living document. Propose changes in Discussions. ✅ = done, 🚧 = in progress, 💡 = open for contributors.

## v0.1: first light ✅
- ✅ Matter-conserving ecosystem: light, nutrients, algae, detritus, decomposition
- ✅ Seven cell types and body-plan development; multicellularity evolves from LUCA
- ✅ RNN brains, 27 senses, 5 behaviours; asexual and sexual reproduction; speciation and phylogeny
- ✅ Kleiber, Q10, Michaelis–Menten, Lambert–Beer, Gompertz–Makeham, low-Reynolds-number locomotion
- ✅ CA Lab: Lenia (*Orbium*) and Game of Life
- ✅ FastAPI server, binary streaming, snapshots, headless experiments
- ✅ Blender procedural models and Three.js observatory

## v0.2: everyone can play
- ✅ **In-browser engine (Pyodide)**: the GitHub Pages site runs the real Python engine with no server
- 💡 Public read-only demo server (Docker image is ready: `docker run -e LIFESYNTH_READONLY=1 …`)
- 💡 Guided tour for classrooms ("follow a lineage", "cause a nutrient bloom")
- 💡 Translations of the Biology tab
- 💡 Recording and replay of a run as a shareable file; GIF and video export

- ✅ **Gene Lab**: edit a virtual cell's genome and follow the effect through transcriptome, proteome,
  metabolome and phenome, then run competition assays in the dish
- 💡 SBML export and import for the virtual cell (interoperability with COPASI and tellurium)
- 💡 Stochastic gene expression (noise) and single-cell variability
- 💡 Fit the virtual cell to real omics data (e.g. *Chlamydomonas* growth and proteomics)

## v0.3: deeper biology
- 💡 Let the virtual-cell gene regulatory network evolve inside the dish (mutations in promoters and enzymes)
- 💡 **Germline vs soma**: only germ cells can make zygotes (Michod's fitness decoupling)
- 💡 **Gene regulatory networks** for development: cell fate from position and morphogens
- 💡 Aggregative multicellularity (slime-mould-like), with cheaters
- 💡 Soft-body colonies: bonds that bend and break under packing stress (Jacobeen et al. 2017)
- 💡 Multiple pheromone channels and quorum-sensing thresholds
- 💡 Temperature gradients and seasons; spatially varying nutrients (upwelling)
- 💡 Calibrate parameters against measured protist physiology

## v0.4: scale
- 💡 GPU backend (CuPy, JAX or WebGPU) for 100k+ cells
- 💡 Larger worlds with chunked fields, and multiple dishes with migration (metapopulations)
- 💡 Distributed "world server" with many simultaneous viewers

## Research milestones
- 💡 Reproduce a **predation → multicellularity** result in silico (cf. Boraas et al. 1998)
- 💡 Measure **evolvability**: does the evolved mutation rate track environmental change?
- 💡 Publish an open dataset of long runs (history CSV and phylogenies)
