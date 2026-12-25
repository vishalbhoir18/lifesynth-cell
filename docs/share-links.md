# Shareable links

The **Copy share link** button (next to Snapshot) copies a URL that reproduces the current preset, seed, and any non-default parameters:

```
?v=1&preset=<preset>&seed=<int>&eng=<engine-version>&p.<name>=<value>
```

- `v` — link format version (currently `1`).
- `preset`, `seed` — applied on load, then the simulation resets so the run starts from that seed.
- `eng` — engine version the link was created with, for spotting stale links. (Not `engine`: that parameter selects the browser/server engine.)
- `p.<name>` — one entry per parameter that differs from its default.

Opening a link never fails: unknown presets/parameters are ignored, non-numeric values are dropped, numbers are clamped to the parameter's schema range, and a toast lists every adjustment that was made.
