"""Command line: ``lifesynth serve | run | bench | export-archetypes``."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .config import WorldConfig


def _config(args) -> WorldConfig:
    cfg = WorldConfig.from_file(args.config) if getattr(args, "config", None) else WorldConfig()
    overrides = {}
    for key in ("seed", "preset"):
        val = getattr(args, key, None)
        if val is not None:
            overrides[key] = val
    for item in getattr(args, "set", None) or []:
        k, _, v = item.partition("=")
        overrides[k.strip()] = json.loads(v) if v and v[0] in "[{0123456789-tf" else v
    if overrides:
        cfg.update(overrides, live_only=False)
    return cfg


def cmd_serve(args) -> None:
    import uvicorn

    from .server import SimulationHost, create_app
    from .world import World

    world = World.load(args.load) if args.load else None
    readonly = args.readonly or os.environ.get("LIFESYNTH_READONLY") == "1"
    host = SimulationHost(config=_config(args), world=world, tps=args.tps, frame_hz=args.fps, readonly=readonly)
    app = create_app(host, static_dir=Path(args.static) if args.static else None)
    print(f"Lifesynth Cell {__version__}: http://{args.host}:{args.port}  (WebSocket /ws, lab /ws/lab)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _nonnegative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be at least 0")
    return number


def _seed_list(value: str) -> list[int]:
    from .replicate import parse_seeds

    try:
        return parse_seeds(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def cmd_replicate(args) -> int:
    from types import SimpleNamespace

    from .replicate import run_replicates

    treatment = _config(args)
    control = None
    if args.control:
        control_args = SimpleNamespace(**vars(args))
        control_args.config = args.control
        control = _config(control_args)
    if args.stats_interval is not None:
        treatment.stats_interval = args.stats_interval
        if control is not None:
            control.stats_interval = args.stats_interval
    return run_replicates(
        seeds=args.seeds,
        ticks=args.ticks,
        jobs=args.jobs,
        out=Path(args.out),
        treatment=treatment,
        control=control,
    )


def cmd_run(args) -> None:
    from .world import World

    cfg = _config(args)
    world = World.load(args.load) if args.load else World(cfg)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    report = max(1, args.ticks // 20)
    for i in range(args.ticks):
        world.step()
        if (i + 1) % report == 0 and not args.quiet:
            s = world.history[-1] if world.history else {}
            rate = (i + 1) / (time.perf_counter() - t0)
            print(f"tick {world.tick:>8}  pop {s.get('population', 0):>5}  species {s.get('species', 0):>4}  "
                  f"mean cells {s.get('mean_cells', 0):>5}  gen {s.get('max_generation', 0):>4}  ({rate:.0f} tps)")
    rows = list(world.history)
    if rows:
        keys = [k for k in rows[0] if k != "cell_types"]
        with open(out / "history.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(keys + [f"cells_type{i}" for i in range(len(rows[0]["cell_types"]))])
            for r in rows:
                w.writerow([r[k] for k in keys] + r["cell_types"])
    (out / "species.json").write_text(json.dumps(world.species.tree(min_peak=1), indent=1), encoding="utf-8")
    (out / "events.json").write_text(json.dumps(list(world.events), indent=1), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps({"config": cfg.to_dict(), **world.summary()}, indent=1,
                                                 default=str), encoding="utf-8")
    world.save(out / "snapshot.npz")
    print(f"wrote {out}/history.csv, species.json, events.json, summary.json, snapshot.npz "
          f"in {time.perf_counter() - t0:.1f}s")


def cmd_bench(args) -> None:
    from .world import World

    world = World(_config(args))
    t0 = time.perf_counter()
    world.step(args.ticks)
    dt = time.perf_counter() - t0
    print(f"{args.ticks} ticks in {dt:.2f}s = {1000 * dt / args.ticks:.2f} ms/tick, "
          f"population {len(world.orgs)}, cells {int(world.orgs.n_cells.sum())}")


def cmd_export_archetypes(args) -> None:
    from . import celltypes, presets

    data = {"version": __version__, "cell_types": celltypes.describe(), **presets.describe(),
            "cell_spacing": 1.84}
    Path(args.out).write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"wrote {args.out}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lifesynth", description="Lifesynth Cell artificial-life lab")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def world_args(sp):
        sp.add_argument("--config", help="TOML/JSON file with WorldConfig parameters")
        sp.add_argument("--seed", type=int)
        sp.add_argument("--preset", choices=["ecosystem", "primordial", "predator_prey"])
        sp.add_argument("--set", action="append", metavar="KEY=VALUE", help="override any parameter")
        sp.add_argument("--load", help="start from a snapshot (.npz)")

    s = sub.add_parser("serve", help="run the live server")
    world_args(s)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--tps", type=float, default=30.0, help="ticks per second at 1x speed")
    s.add_argument("--fps", type=float, default=20.0, help="frames per second sent to browsers")
    s.add_argument("--readonly", action="store_true", help="disable controls (public demo)")
    s.add_argument("--static", help="directory with the built frontend")
    s.set_defaults(fn=cmd_serve)

    r = sub.add_parser("run", help="headless experiment; writes CSV/JSON results")
    world_args(r)
    r.add_argument("--ticks", type=int, default=20000)
    r.add_argument("--out", default="runs/latest")
    r.add_argument("--quiet", action="store_true")
    r.set_defaults(fn=cmd_run)

    rep = sub.add_parser(
        "replicate", help="run seeds in parallel and write summary statistics"
    )
    rep.add_argument("--config", help="treatment config file (JSON or TOML)")
    rep.add_argument("--control", help="paired control config file (JSON or TOML)")
    rep.add_argument("--preset", choices=["ecosystem", "primordial", "predator_prey"])
    rep.add_argument("--set", action="append", metavar="KEY=VALUE", help="override any parameter")
    rep.add_argument("--seeds", required=True, type=_seed_list, help="for example 1..20 or 1,3,5")
    rep.add_argument("--ticks", type=_nonnegative_int, default=10000)
    rep.add_argument("--jobs", type=_positive_int, default=os.cpu_count() or 1)
    rep.add_argument("--stats-interval", type=_positive_int, help="history sample interval in ticks")
    rep.add_argument("--out", default="results", help="output directory")
    rep.set_defaults(fn=cmd_replicate)

    b = sub.add_parser("bench", help="measure simulation speed")
    world_args(b)
    b.add_argument("--ticks", type=int, default=2000)
    b.set_defaults(fn=cmd_bench)

    e = sub.add_parser("export-archetypes", help="write archetype body plans as JSON (used by Blender)")
    e.add_argument("--out", default="archetypes.json")
    e.set_defaults(fn=cmd_export_archetypes)

    args = p.parse_args(argv)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
