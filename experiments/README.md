# Experiments

Each `.toml` file states a hypothesis and the parameters that test it. Run one headless:

```bash
lifesynth run --config experiments/primordial.toml --ticks 60000 --out runs/primordial
```

This writes `runs/<name>/history.csv` (time series), `species.json` (phylogeny), `events.json`
(milestones), `summary.json` and `snapshot.npz`. Open the snapshot in the live viewer with
`lifesynth serve --load runs/<name>/snapshot.npz`.

| File | Question |
|---|---|
| `baseline.toml` | Reference ecosystem: how long do all trophic levels coexist? |
| `primordial.toml` | How fast does multicellularity evolve from a single-celled LUCA? |
| `size_refuge_off.toml` | Is predation with a size refuge what drives multicellularity? (Boraas et al. 1998) |
| `warming.toml` | How do +10 °C (Q10 = 2) and a higher metabolic bill reshape the food web? |
| `eutrophication.toml` | Does doubling dissolved nutrients stabilise or destabilise the ecosystem (paradox of enrichment)? |
| `asexual_only.toml` | Does sex speed up adaptation here (Fisher–Muller)? |

Use several seeds (`--seed 1`, `--seed 2`, …) before drawing conclusions. Evolution is stochastic.
Share results with the **Experiment report** issue template.

## Replicate experiments

Run the same config across many seeds in parallel:

```bash
lifesynth replicate --config experiments/primordial.toml --seeds 1..20 --ticks 50000 --out results/ --jobs 4
```

Each seed runs in its own worker process. The output directory receives two files.

`summary.csv` has one row for each seed. It records the status and error for that seed plus the final history metrics, including population, biomass, mean cells, multicellular fraction, trophic counts, strain counts and cell type counts.

`timeseries.csv` has one row for each history sample tick. Every numeric history metric has a mean column and a sample standard deviation column across the successful seeds at that tick. Use `--stats-interval` to change the sample interval for a replicate run.

A failed seed stays in `summary.csv` with `status` set to `failed`. The command also prints the seed and error to standard error and exits with status 1 after writing both files. Successful seeds still contribute to `timeseries.csv`.

Add `--control` with a second config to run the same seeds under both conditions:

```bash
lifesynth replicate --config experiments/warming.toml --control experiments/baseline.toml --seeds 1..20 --ticks 50000 --out results/warming/ --jobs 4
```

With a control, `summary.csv` uses `treatment_`, `control_` and `delta_` column prefixes. Each delta is the treatment value minus the paired control value for the same seed. `timeseries.csv` reports the same three groups at each sample tick, with delta statistics calculated from the paired seed differences. A shared `--preset` or `--set` value applies to both conditions, while each config file supplies the condition specific values.
