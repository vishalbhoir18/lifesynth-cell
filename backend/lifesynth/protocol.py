"""Binary frame format streamed to the 3D frontend.

A frame is::

    b"LSF1" | uint32 header_length | header JSON (space-padded to 4 bytes) | sections...

The header lists every section's ``name``, ``dtype`` (f4/u1/u2/u4), ``shape``, byte
``offset`` (relative to the end of the header) and ``nbytes``. Each section is padded
to a multiple of 4 bytes, so the browser can view it without copying (``new
Float32Array(buffer, offset, n)``). The format is documented in docs/architecture.md and
decoded by ``frontend/src/net/protocol.js``.

World frame sections:

* ``orgs``     f4 (N, 7): x, y, angle, energy fraction, health, species id, cell count
* ``org_id``   u4 (N,):   organism id
* ``org_strain`` u2 (N,): Gene Lab strain id (0 = natural); ``org_role`` u1 (N,): ecological role
* ``cells``    f4 (M, 6): x, y, angle, radius, cell type, hue
* ``cell_org`` u4 (M,):   row in ``orgs`` that the cell belongs to
* ``food``     f4 (F, 4): x, y, biomass, kind (0 algae, 1 detritus)
* optional fields, u1 (G, G): ``nutrients``, ``light``, ``pheromone``
"""

from __future__ import annotations

import json
import struct

import numpy as np

from .celltypes import LIPOCYTE
from .genome import decode_traits

MAGIC = b"LSF1"
_CODES = {np.dtype(np.float32): "f4", np.dtype(np.uint8): "u1", np.dtype(np.uint16): "u2",
          np.dtype(np.uint32): "u4"}
_DTYPES = {v: k for k, v in _CODES.items()}


def encode(header: dict, sections: dict[str, np.ndarray]) -> bytes:
    meta, blobs, offset = [], [], 0
    for name, arr in sections.items():
        arr = np.ascontiguousarray(arr)
        if arr.dtype not in _CODES:
            raise TypeError(f"section {name}: unsupported dtype {arr.dtype}")
        raw = arr.tobytes()
        pad = (-len(raw)) % 4
        meta.append({"name": name, "dtype": _CODES[arr.dtype], "shape": list(arr.shape), "offset": offset,
                     "nbytes": len(raw)})
        blobs.append(raw + b"\0" * pad)
        offset += len(raw) + pad
    hb = json.dumps({**header, "sections": meta}, separators=(",", ":")).encode("utf-8")
    hb += b" " * ((-len(hb)) % 4)
    return MAGIC + struct.pack("<I", len(hb)) + hb + b"".join(blobs)


def decode(buf: bytes) -> tuple[dict, dict[str, np.ndarray]]:
    if buf[:4] != MAGIC:
        raise ValueError("not a Lifesynth Cell frame")
    (hlen,) = struct.unpack("<I", buf[4:8])
    header = json.loads(buf[8 : 8 + hlen].decode("utf-8"))
    base = 8 + hlen
    out = {}
    for s in header["sections"]:
        dt = _DTYPES[s["dtype"]]
        start = base + s["offset"]
        out[s["name"]] = np.frombuffer(buf, dtype=dt, count=s["nbytes"] // dt.itemsize, offset=start).reshape(
            s["shape"])
    return header, out


def world_frame(world, fields: bool = False, extra: dict | None = None) -> bytes:
    O, F, env, cfg = world.orgs, world.food, world.env, world.cfg
    N = len(O)
    oi, ci, cpos, ctype = world.cell_positions()
    if N:
        tr = decode_traits(O.traits)
        area = tr["size"] ** 2
        lipo = (O.cell_type == LIPOCYTE).sum(axis=1)
        storage = (cfg.cell_storage * O.n_cells + cfg.lipocyte_storage * lipo) * area
        efrac = np.clip(O.energy / np.maximum(storage, 1e-9), 0, 1)
        size, hue = tr["size"], tr["hue"]
    else:
        efrac = size = hue = np.zeros(0)
    orgs = np.empty((N, 7), np.float32)
    if N:
        orgs[:, 0:2] = O.pos
        orgs[:, 2] = O.angle
        orgs[:, 3] = efrac
        orgs[:, 4] = np.clip(O.health, 0, 1)
        orgs[:, 5] = O.species
        orgs[:, 6] = O.n_cells
    M = len(oi)
    cells = np.empty((M, 6), np.float32)
    if M:
        cells[:, 0:2] = cpos
        cells[:, 2] = O.angle[oi] + O.cell_dir[oi, ci]
        cells[:, 3] = size[oi]
        cells[:, 4] = ctype
        cells[:, 5] = hue[oi]
    food = np.empty((len(F), 4), np.float32)
    if len(F):
        food[:, 0:2] = F.pos
        food[:, 2] = F.energy
        food[:, 3] = F.kind
    sections = {
        "orgs": orgs,
        "org_id": O.id.astype(np.uint32),
        "org_strain": O.strain.astype(np.uint16),
        "org_role": world.trophic_roles().astype(np.uint8),  # 0 producer, 1 herbivore, 2 omnivore, 3 carnivore
        "cells": cells,
        "cell_org": oi.astype(np.uint32),
        "food": food,
    }
    header = {
        "type": "frame",
        "tick": world.tick,
        "day": world.tick / max(1, cfg.day_length),
        "day_phase": env.day_phase,
        "day_factor": env.day_factor,
        "population": N,
        "cells": M,
        "food": len(F),
        "species_alive": sum(1 for s in world.species.species.values() if s.count > 0),
        "dish_radius": cfg.dish_radius,
        "grid": env.G,
        "event_seq": world.event_seq,
        "fields": bool(fields),
    }
    if fields:
        inside = env.mask
        mean = float(env.nutrients[inside].mean()) if inside.any() else 1.0
        scale = max(0.5, 2.5 * mean)
        sections["nutrients"] = (np.clip(env.nutrients / scale, 0, 1) * 255).astype(np.uint8)
        sections["light"] = (np.clip(env.light / max(1.0, cfg.light_intensity), 0, 1) * 255).astype(np.uint8)
        sections["pheromone"] = (np.tanh(2.0 * env.pheromone) * 255).astype(np.uint8)
        header["nutrient_scale"] = scale
    if extra:
        header.update(extra)
    return encode(header, sections)


def lab_frame(lab, extra: dict | None = None) -> bytes:
    header = lab.header()
    if extra:
        header.update(extra)
    return encode(header, {"grid": lab.grid_u8()})
