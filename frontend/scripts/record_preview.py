"""Record a short run of the real engine for the start-up preview.

On a first visit the in-browser engine downloads about 30 MB (Python, NumPy, SciPy) before the
dish can start. Meanwhile the page replays this recording with the normal 3D renderer, so the
visitor sees living organisms at once. The output, ``frontend/public/preview/dish.bin``, is about
200 KB and is decoded by ``frontend/src/render/preview.js``.

Run it from the repository root after changing the engine or its default world:

    python frontend/scripts/record_preview.py

It uses the engine in ``backend/`` of this checkout (NumPy and SciPy must be installed).

File format: the same container as the live frames (``backend/lifesynth/protocol.py``),
``b"LSF1" | uint32 header length | header JSON | 4-byte-aligned sections``, with
``header["type"] == "preview"`` and these sections (little-endian):

* ``track_id``   u4 (T,)     organism id of each track (a track is one organism with one body plan)
* ``track_span`` u2 (T, 4)   first frame, number of frames, first row in ``cell_local``, number of cells
* ``track_pose`` i2 (P, 3)   x, y (``pos_scale`` per unit) and heading (pi / 32767 per step) of every
  track in every frame it is alive, track after track
* ``cell_local`` i2 (C, 4)   cell offset x, y in the organism's frame (``local_scale`` per unit),
  heading relative to the organism (pi / 32767), radius (``radius_scale`` per unit)
* ``cell_info``  u1 (C, 2)   cell type, hue (/255)
* ``food_pos``   i2 (F, 2)   x, y (``pos_scale`` per unit); food particles never move
* ``food_span``  u2 (F, 2)   first frame, number of frames
* ``food_info``  u1 (F, 3)   kind (0 algae, 1 detritus), biomass in the first and last frame
  (``biomass_scale`` per unit)
* ``day``        u1 (K,)     daylight factor of every frame (/255)
* ``nutrients``, ``light``, ``pheromone`` u1 (G, G): the fields in the first frame
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from lifesynth import World, WorldConfig, __version__, api, protocol  # noqa: E402

POS_SCALE = 64  # 1/64 of a cell radius; the dish is at most 400 units wide
LOCAL_SCALE = 256
RADIUS_SCALE = 1024
BIOMASS_SCALE = 64
ANGLE_SCALE = 32767 / math.pi
CODES = {np.dtype(np.uint8): "u1", np.dtype(np.uint16): "u2", np.dtype(np.uint32): "u4", np.dtype(np.int16): "i2"}


def encode(header: dict, sections: dict[str, np.ndarray]) -> bytes:
    """The LSF1 container of protocol.py, with int16 sections allowed."""
    meta, blobs, offset = [], [], 0
    for name, arr in sections.items():
        arr = np.ascontiguousarray(arr)
        raw = arr.tobytes()
        pad = (-len(raw)) % 4
        meta.append({"name": name, "dtype": CODES[arr.dtype], "shape": list(arr.shape), "offset": offset,
                     "nbytes": len(raw)})
        blobs.append(raw + b"\0" * pad)
        offset += len(raw) + pad
    hb = json.dumps({**header, "sections": meta}, separators=(",", ":")).encode("utf-8")
    hb += b" " * ((-len(hb)) % 4)
    return protocol.MAGIC + struct.pack("<I", len(hb)) + hb + b"".join(blobs)


def wrap(a: np.ndarray) -> np.ndarray:
    return (a + np.pi) % (2 * np.pi) - np.pi


def q16(values: np.ndarray, scale: float) -> np.ndarray:
    return np.clip(np.round(values * scale), -32767, 32767).astype(np.int16)


def record(seed: int, start: int, frames: int, ticks_per_frame: int):
    world = World(WorldConfig(seed=seed))
    world.step(start)
    shots = []
    for k in range(frames):
        if k:
            world.step(ticks_per_frame)
        shots.append(protocol.decode(protocol.world_frame(world, fields=(k == 0))))
    return world, shots


def build(world, shots, ticks_per_frame: int, frame_ms: int) -> bytes:
    tracks = []  # dicts: id, first, poses (list), cells (array C x 6: lx, ly, angle, radius, type, hue)
    open_tracks: dict[int, dict] = {}
    food: list[dict] = []
    open_food: dict[tuple, dict] = {}
    day = []
    for k, (header, s) in enumerate(shots):
        day.append(header["day_factor"])
        orgs, ids, cells, cell_org = s["orgs"], s["org_id"], s["cells"], s["cell_org"]
        order = np.argsort(cell_org, kind="stable")
        starts = np.searchsorted(cell_org[order], np.arange(len(orgs) + 1))
        now: dict[int, dict] = {}
        for j in range(len(orgs)):
            x, y, a = (float(v) for v in orgs[j, :3])
            rows = cells[order[starts[j] : starts[j + 1]]]
            c, sn = math.cos(-a), math.sin(-a)
            dx, dy = rows[:, 0] - x, rows[:, 1] - y
            local = np.stack([c * dx - sn * dy, sn * dx + c * dy, wrap(rows[:, 2] - a), rows[:, 3], rows[:, 4],
                              rows[:, 5]], axis=1)
            oid = int(ids[j])
            t = open_tracks.get(oid)
            if t is None or len(t["cells"]) != len(local) or np.abs(t["cells"][:, :2] - local[:, :2]).max() > 0.02:
                t = {"id": oid, "first": k, "poses": [], "cells": local}  # new organism, or its body changed
                tracks.append(t)
            t["poses"].append((x, y, a))
            now[oid] = t
        open_tracks = now
        F = s["food"]
        seen: dict[tuple, dict] = {}
        for i in range(len(F)):
            key = (F[i, 0].tobytes(), F[i, 1].tobytes(), int(F[i, 3]))
            p = open_food.get(key)
            if p is None:
                p = {"x": float(F[i, 0]), "y": float(F[i, 1]), "kind": int(F[i, 3]), "first": k,
                     "e0": float(F[i, 2])}
                food.append(p)
            p["last"] = k
            p["e1"] = float(F[i, 2])
            seen[key] = p
        open_food = seen

    span = np.zeros((len(tracks), 4), np.uint16)
    poses, local, info = [], [], []
    row = 0
    for n, t in enumerate(tracks):
        span[n] = (t["first"], len(t["poses"]), row, len(t["cells"]))
        row += len(t["cells"])
        poses.append(np.asarray(t["poses"], np.float64))
        local.append(t["cells"])
    poses = np.concatenate(poses)
    local = np.concatenate(local)
    pose_q = np.stack([q16(poses[:, 0], POS_SCALE), q16(poses[:, 1], POS_SCALE), q16(wrap(poses[:, 2]), ANGLE_SCALE)],
                      axis=1)
    local_q = np.stack([q16(local[:, 0], LOCAL_SCALE), q16(local[:, 1], LOCAL_SCALE), q16(local[:, 2], ANGLE_SCALE),
                        q16(local[:, 3], RADIUS_SCALE)], axis=1)
    info = np.stack([local[:, 4], np.clip(np.round(local[:, 5] * 255), 0, 255)], axis=1).astype(np.uint8)
    fpos = np.array([(p["x"], p["y"]) for p in food], np.float64)
    fspan = np.array([(p["first"], p["last"] - p["first"] + 1) for p in food], np.uint16)
    finfo = np.array([(p["kind"], min(255, round(p["e0"] * BIOMASS_SCALE)), min(255, round(p["e1"] * BIOMASS_SCALE)))
                      for p in food], np.uint8)
    first = shots[0]
    sections = {
        "track_id": np.array([t["id"] for t in tracks], np.uint32),
        "track_span": span,
        "track_pose": pose_q,
        "cell_local": local_q,
        "cell_info": info,
        "food_pos": np.stack([q16(fpos[:, 0], POS_SCALE), q16(fpos[:, 1], POS_SCALE)], axis=1),
        "food_span": fspan,
        "food_info": finfo,
        "day": np.clip(np.round(np.asarray(day) * 255), 0, 255).astype(np.uint8),
        "nutrients": first[1]["nutrients"],
        "light": first[1]["light"],
        "pheromone": first[1]["pheromone"],
    }
    cfg = world.cfg
    header = {
        "type": "preview",
        "version": 1,
        "engine_version": __version__,
        "seed": cfg.seed,
        "preset": cfg.preset,
        "frames": len(shots),
        "frame_ms": frame_ms,
        "ticks_per_frame": ticks_per_frame,
        "tick0": first[0]["tick"],
        "dish_radius": cfg.dish_radius,
        "grid": first[0]["grid"],
        "pos_scale": POS_SCALE,
        "local_scale": LOCAL_SCALE,
        "radius_scale": RADIUS_SCALE,
        "biomass_scale": BIOMASS_SCALE,
        "cell_types": [{"name": c["name"], "color": c["color"]} for c in api.describe(world)["cell_types"]],
    }
    return encode(header, sections)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seed", type=int, default=7, help="world seed (the UI's default is 7)")
    ap.add_argument("--start", type=int, default=450, help="ticks to run before recording (450 = mid-morning)")
    ap.add_argument("--frames", type=int, default=150, help="frames to record")
    ap.add_argument("--ticks-per-frame", type=int, default=6, help="6 ticks at 5 frames/s = the 1x speed")
    ap.add_argument("--frame-ms", type=int, default=200, help="playback interval")
    ap.add_argument("--out", default=str(ROOT / "frontend" / "public" / "preview" / "dish.bin"))
    args = ap.parse_args()
    world, shots = record(args.seed, args.start, args.frames, args.ticks_per_frame)
    data = build(world, shots, args.ticks_per_frame, args.frame_ms)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[record-preview] {len(shots)} frames, ticks {shots[0][0]['tick']}-{shots[-1][0]['tick']}: "
          f"{len(data) / 1024:.0f} KB -> {out}")


if __name__ == "__main__":
    main()
