# lifesynth (backend)

This is the simulation engine and live server for **Lifesynth Cell**. The project overview is in the
[top-level README](../README.md).

```bash
pip install -e ".[dev]"      # from this folder
lifesynth serve              # live world on http://localhost:8000 (WebSocket /ws)
lifesynth run --ticks 20000 --out runs/baseline   # headless experiment, writes CSV/JSON
pytest                       # test suite (biomass conservation, genetics, Lenia, server)
```

Package layout:

| Module | Responsibility |
|---|---|
| `celltypes.py` | The seven cell types and what each one can do |
| `genome.py` | Traits, body-plan genes, mutation, recombination, genetic distance |
| `brain.py` | Batched recurrent neural networks (sense → think → act) |
| `environment.py` | Light, dissolved nutrients and pheromone fields; diffusion (Fick's law) |
| `world.py` | The tick loop: physiology, ecology, development, reproduction, death |
| `species.py` | Speciation, binomial names, phylogeny |
| `presets.py` | Ancestral (LUCA) and archetype genomes, world presets |
| `lenia.py` | Lenia and Conway's Game of Life lab |
| `protocol.py` | Binary frame format streamed to the 3D frontend |
| `api.py` | Transport-independent API used by the server and the in-browser (Pyodide) build |
| `server.py` | FastAPI app, simulation thread, WebSocket streaming |
| `cli.py` | `lifesynth serve / run / bench / export-archetypes` |
