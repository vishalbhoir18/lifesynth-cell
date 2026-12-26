# Architecture

```mermaid
flowchart TB
    subgraph offline["Asset pipeline (offline)"]
        B["blender/build_models.py"] -->|"glTF .glb"| M["frontend/public/models/"]
        B -->|"renders"| I["docs/images/"]
        X["lifesynth export-archetypes"] -->|"archetypes.json"| B
    end
    subgraph server["Python: lifesynth"]
        CFG["config.py<br/>WorldConfig + schema"] --> W
        G["genome.py · brain.py · celltypes.py"] --> W
        ENV["environment.py<br/>light · nutrients · pheromone"] --> W
        W["world.py<br/>tick loop"] --> SP["species.py<br/>phylogeny"]
        W --> P["protocol.py<br/>binary frames"]
        W --> API["api.py<br/>transport-independent"]
        LAB["lenia.py"] --> P
        API --> SRV["server.py<br/>FastAPI · sim thread"]
        P --> SRV
        CLI["cli.py<br/>serve · run · bench"] --> SRV
    end
    subgraph web["Browser: Three.js"]
        NET["net/client.js · protocol.js"] --> APP["app.js"]
        APP --> R1["render/organisms.js<br/>instanced cells + shaders"]
        APP --> R2["render/scene.js<br/>dish + fields"]
        APP --> R3["render/lab.js<br/>CA height field"]
        APP --> UI["ui/ charts · inspector · phylogeny · about"]
    end
    M --> R1
    SRV -- "WS /ws (20 Hz binary)" --> NET
    SRV -- "WS /ws/lab" --> NET
    SRV -- "REST /api/*" --> NET
```

## Backend

### Data layout

`World` keeps organisms in a **struct of arrays** (`Population`, see `ORG_FIELDS` in `world.py`),
so every stage of the tick is a vectorised NumPy operation over the whole population. Cells live in
fixed slots `(N, 12)` per organism, with `-1` meaning "no cell". Lookup tables in `celltypes.py` have
a trailing zero row, so that `-1` indexes zeros. Neighbour queries use `scipy.spatial.cKDTree`.

A typical step costs **2–5 ms** for 150–1,400 organisms on a laptop CPU (`lifesynth bench`).

### The tick (`World._step`)

1. `_derive`: per-organism capacities from cell types (photosynthesis, motor, storage, upkeep, mass)
2. `_sense`: KD-tree queries for the nearest algae, detritus and organism; field gradients
3. `brain.forward`: batched RNN (`matmul` over `(N, H, I)`)
4. `_move`: overdamped Stokes dynamics plus Brownian noise
5. `_collide`: cell–cell contacts (pairs), mass-weighted separation, dish wall
6. `_photosynthesis`, `_feed`, `_predation`, `_metabolism`: all matter transfers are conservative
7. `_mortality`, `_mating`, `_develop`, `_reproduce`, `_remove_dead`
8. `_food_dynamics`, `Environment.step` (diffusion), then species counts and statistics

### Concurrency

`SimulationHost` runs the world on **one dedicated thread**. HTTP and WebSocket handlers never touch
the world. They submit closures with `host.call(fn)`, which run *between* ticks on the simulation
thread and resolve an `asyncio`-wrapped future. There are no locks, and the world is always
consistent.

### Determinism and snapshots

All randomness comes from `world.rng` (NumPy PCG64). A snapshot (`World.save`) is a compressed
`.npz` file holding every array plus a JSON metadata blob (config, RNG state, species registry,
history). **There are no pickles**, so loading a snapshot from a stranger cannot execute code.
`tests/test_world.py::test_snapshot_round_trip_continues_identically` checks that a loaded snapshot
continues **bit-identically**.

## Frame protocol

```
"LSF1" | uint32 header_len | header JSON (space-padded to 4 bytes) | section bytes (each padded to 4)
```

The header lists `sections: [{name, dtype: f4|u1|u2|u4, shape, offset, nbytes}]` plus world
metadata (tick, day phase, population, …). Each section is padded to 4 bytes, so the browser can
build typed-array views without copying.

| Section | dtype | Shape | Columns |
|---|---|---|---|
| `orgs` | f4 | N×7 | x, y, angle, energy fraction, health, species id, cell count |
| `org_id` | u4 | N | organism id |
| `cells` | f4 | M×6 | x, y, angle, radius, cell type, hue |
| `cell_org` | u4 | M | row in `orgs` |
| `food` | f4 | F×4 | x, y, biomass, kind (0 algae, 1 detritus) |
| `nutrients`, `light`, `pheromone` | u1 | G×G | sent every 8th frame |

Lab frames carry a single `grid` section (u1, size×size).

## Frontend

- **Coordinates**: simulation `(x, y)` maps to three.js `(x, 0, −y)`, and heading θ maps to `rotation.y = θ`.
- **Models** (`render/models.js`): glTF from Blender. Parts named `membrane*` become one translucent
  geometry, `flagellum*` parts get `aFlag = 1`, and all other parts are merged with their material
  colour baked into vertex colours. Each cell type is therefore **two instanced draw calls** (body
  and membrane), whatever the population size.
- **Shaders**: a fresnel membrane (additive glow), and a patched `MeshStandardMaterial` that adds
  per-vertex emission and a travelling-wave flagellum.
- **Interpolation**: frames arrive at about 20 Hz. Each cell is stored in its organism's local frame,
  and organism poses are interpolated between the last two frames, so motion is smooth at display
  rate.

## In-browser mode (Pyodide)

`frontend/scripts/bundle-engine.mjs` copies the pure-Python modules of `backend/lifesynth` (everything
except `server.py`, `cli.py` and `__main__.py`) into `public/engine/`. `src/net/engine-worker.js`
loads Pyodide, NumPy and SciPy from the jsDelivr CDN, writes those modules into Pyodide's virtual
file system, and runs the world in a Web Worker. It answers the same `/api/*` paths through
`api.py`, and emits the same binary frames through `protocol.py`. `WorkerClient` exposes the same
interface as `ServerClient`, so the UI never knows which engine it is talking to. One codebase
serves both paths, and a typical tick costs about 5 ms in WebAssembly.

Start-up: the page first tries the server. A production build with no server switches to the
in-browser engine on its own; a browser asking to save data gets a "Start the dish" button instead,
and `npm run dev` (or an explicit `?server=`) keeps waiting for the server, with a button to use the
browser. The worker reports progress by stage (Python, NumPy & SciPy, engine, first cells), counting
the bytes it downloads, and `ui/boot.js` shows it in the welcome dialog and in a card at the bottom
of the screen. Until the first live frame, `render/preview.js` plays `public/preview/dish.bin`, a
150-frame recording of the real engine (about 210 KB, positions stored as 16-bit integers).
Regenerate it with `python frontend/scripts/record_preview.py` after changes that alter how the
dish looks.

## Extension points

| Want to… | Touch |
|---|---|
| add a cell type | `celltypes.py`, `blender/build_models.py`, `docs/biology.md` |
| add a sense or behaviour | `brain.py` (`INPUT_INFO` / `OUTPUT_INFO`), `World._sense` or the relevant action |
| add a world parameter | `config.py` (it appears in the UI automatically if `live=True`) |
| add an archetype or preset | `presets.py` (it appears in the spawn menu automatically) |
| add a statistic | `World._record_stats`, `frontend/src/app.js#drawCharts` |
| add a CA | `lenia.py` (`Lab`, `LAB_PRESETS`) |
| add a gene or reaction to the virtual cell | `vcell.py` (`GENES`, `REGULATION`, `Model.evaluate`) plus `POS` in `frontend/src/ui/genelab.js` |
| add a Gene Lab experiment | `vcell.presets()` (it appears in the Experiment menu automatically) |

## Gene Lab data flow

`POST /api/vcell/simulate` runs on a worker thread, not the simulation thread, so the dish keeps
ticking. It integrates the wild type (cached per environment) and the edited cell with SciPy's
LSODA: first to steady state, then through the perturbation. It returns the omics layers, the log₂
fold changes, the time series and the ecological multipliers. `POST /api/vcell/release` computes
the multipliers off-thread, then spawns the engineered organisms and their controls on the
simulation thread. Each organism stores `strain` and `vmult` (6 floats), which children inherit
and which scale photosynthesis, digestion, motility, storage, growth speed and photo-damage.

## Timeline rewind and fork

`SimulationHost` owns a `RunHistory` in both the server and the in browser
engine. It records a whole world snapshot every 120 ticks and keeps at most
90, so memory stays bounded while roughly the last 10,800 ticks remain
available. Snapshots use the same pickle free format as save and load and
include the random generator state. Rewinding therefore replays the same
future exactly, while forking restores the snapshot and replaces the seed
so the branch diverges. The timeline endpoints expose snapshot metadata and
a JSON export containing the encoded snapshots.
