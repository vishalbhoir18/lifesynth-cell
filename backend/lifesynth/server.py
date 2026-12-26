"""Live server: one shared world, streamed to every visitor.

The simulation runs on its own thread. HTTP handlers never touch the world directly:
they submit closures with :meth:`SimulationHost.call`, which run between ticks on the
simulation thread. That keeps the world single-threaded and free of locks.

Endpoints (all JSON unless noted):

========================  ====================================================
``GET  /api/info``        static description: cell types, brain I/O, genome, config schema
``GET  /api/state``       tick, speed, paused, summary
``POST /api/control``     ``{"action": "pause"|"resume"|"toggle"|"step"|"speed"|"reset", ...}``
``POST /api/config``      live parameter changes ``{"temperature": 25}``
``POST /api/spawn``       ``{"kind": "grazer"|"algae"|..., "x": 0, "y": 0, "count": 1}``
``POST /api/nutrients``   ``{"amount": 2000}`` nutrient pulse
``GET  /api/organism/ID`` genome, body plan, brain weights and live activations
``GET  /api/species``     species list; ``/api/phylogeny`` for the tree
``GET  /api/history``     statistics time series (``?since=tick``)
``GET  /api/events``      milestones: speciation, extinctions, records (``?since=seq``)
``GET  /api/snapshot``    download the world (.npz); ``POST`` raw bytes to load one
``WS   /ws``              binary world frames (see protocol.py)
``WS   /ws/lab``          Lenia / Game of Life lab, one private instance per socket
========================  ====================================================

Run with ``lifesynth serve``. ``--readonly`` turns off every endpoint that changes the
world, for a public demo server.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import io
import os
import queue
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, api
from .config import WorldConfig
from .history import RunHistory
from .lenia import Lab
from .protocol import lab_frame, world_frame
from .world import World

MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024
SPEEDS = (0.25, 0.5, 1, 2, 4, 8, 16, 0)  # 0 = as fast as possible


class SimulationHost:
    def __init__(self, config: WorldConfig | None = None, world: World | None = None, tps: float = 30.0,
                 frame_hz: float = 20.0, readonly: bool = False) -> None:
        self.world = world or World(config or WorldConfig())
        self.history = RunHistory()
        self.history.reset(self.world)
        self.base_tps = float(tps)
        self.frame_hz = float(frame_hz)
        self.readonly = readonly
        self.speed: float = 1.0
        self.paused = False
        self.frame: bytes = b""
        self.frame_seq = 0
        self.field_every = 8
        self.metrics = {"tps": 0.0, "step_ms": 0.0}
        self._cmds: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._publish()

    # ------------------------------------------------------------------ thread
    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="lifesynth-sim", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def call(self, fn: Callable[[World], Any]) -> concurrent.futures.Future:
        """Run ``fn(world)`` on the simulation thread between two ticks."""
        fut: concurrent.futures.Future = concurrent.futures.Future()
        if self._thread is None:  # not started (tests, CLI): run inline
            try:
                fut.set_result(fn(self.world))
            except Exception as exc:  # noqa: BLE001
                fut.set_exception(exc)
        else:
            self._cmds.put((fn, fut))
        return fut

    def _drain(self) -> None:
        while True:
            try:
                fn, fut = self._cmds.get_nowait()
            except queue.Empty:
                return
            if fut.set_running_or_notify_cancel():
                try:
                    fut.set_result(fn(self.world))
                except Exception as exc:  # noqa: BLE001
                    fut.set_exception(exc)

    def _publish(self) -> None:
        fields = self.frame_seq % self.field_every == 0
        extra = {"paused": self.paused, "speed": self.speed, "tps": round(self.metrics["tps"], 1),
                 "step_ms": round(self.metrics["step_ms"], 2), "readonly": self.readonly}
        self.frame = world_frame(self.world, fields=fields, extra=extra)
        self.frame_seq += 1

    def _run(self) -> None:
        frame_dt = 1.0 / self.frame_hz
        last_frame = time.perf_counter()
        last_rate = prev = last_frame
        debt = 0.0
        steps_since = 0
        step_time = 0.0
        while not self._stop.is_set():
            loop_start = time.perf_counter()
            elapsed, prev = loop_start - prev, loop_start
            self._drain()
            if not self.paused:
                if self.speed == 0:  # max speed: fill the frame interval with work
                    deadline = loop_start + frame_dt * 0.9
                    while time.perf_counter() < deadline:
                        t0 = time.perf_counter()
                        self.world.step()
                        self.history.record(self.world)
                        step_time += time.perf_counter() - t0
                        steps_since += 1
                else:
                    rate = self.base_tps * self.speed
                    debt = min(debt + rate * elapsed, max(2.0, rate * frame_dt * 2))
                    n = int(debt)
                    debt -= n
                    for _ in range(n):
                        t0 = time.perf_counter()
                        self.world.step()
                        self.history.record(self.world)
                        step_time += time.perf_counter() - t0
                        steps_since += 1
            now = time.perf_counter()
            if now - last_rate >= 1.0:
                self.metrics["tps"] = steps_since / (now - last_rate)
                self.metrics["step_ms"] = 1000.0 * step_time / max(steps_since, 1)
                steps_since, step_time, last_rate = 0, 0.0, now
            if now - last_frame >= frame_dt:
                self._publish()
                last_frame = now
            sleep = frame_dt / 4.0 - (time.perf_counter() - loop_start)
            if sleep > 0:
                time.sleep(sleep)

    # ------------------------------------------------------------------ controls
    def control(self, action: str, value: Any = None, config: dict | None = None) -> dict:
        if action == "pause":
            self.paused = True
        elif action == "resume":
            self.paused = False
        elif action == "toggle":
            self.paused = not self.paused
        elif action == "step":
            self.world.step(int(value or 1))
            self.history.record(self.world)
        elif action == "speed":
            v = float(value)
            if v not in SPEEDS:
                raise ValueError(f"speed must be one of {SPEEDS}")
            self.speed = v
        elif action == "reset":
            cfg = WorldConfig.from_dict({**self.world.cfg.to_dict(), **(config or {})})
            self.world = World(cfg)
            self.history.reset(self.world)
        elif action in ("rewind", "fork"):
            if value is None:
                raise ValueError(f"{action} needs a snapshot tick")
            if action == "rewind":
                self.world = self.history.rewind(int(value))
            else:
                seed = (config or {}).get("seed")
                self.world = self.history.fork(
                    int(value), None if seed is None else int(seed)
                )
        else:
            raise ValueError(f"unknown action '{action}'")
        self._publish()
        return {"paused": self.paused, "speed": self.speed, "tick": self.world.tick,
                "timeline": self.history.info(self.world)}


def _default_static() -> Path | None:
    env = os.environ.get("LIFESYNTH_STATIC")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for cand in (here.parents[2] / "frontend" / "dist", Path.cwd() / "frontend" / "dist"):
        if (cand / "index.html").exists():
            return cand
    return None


def create_app(host: SimulationHost | None = None, static_dir: Path | None = None,
               start_thread: bool = True) -> FastAPI:
    host = host or SimulationHost(readonly=os.environ.get("LIFESYNTH_READONLY") == "1")

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_thread:
            host.start()
        yield
        host.stop()

    app = FastAPI(title="Lifesynth Cell", version=__version__, lifespan=lifespan)
    app.state.host = host
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    async def on_sim(fn: Callable[[World], Any]) -> Any:
        try:
            return await asyncio.wrap_future(host.call(fn))
        except (ValueError, KeyError) as exc:
            raise HTTPException(400, str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc

    def guard() -> None:
        if host.readonly:
            raise HTTPException(403, "this server is read-only")

    @app.get("/api/info")
    async def info():
        data = await on_sim(api.describe)
        data["readonly"] = host.readonly
        return data

    @app.get("/api/state")
    async def state():
        summary = await on_sim(api.summary)
        timeline = await on_sim(lambda w: host.history.info(w))
        return {"paused": host.paused, "speed": host.speed, "metrics": host.metrics, "readonly": host.readonly,
                "timeline": timeline, **summary}

    @app.post("/api/control")
    async def control(payload: dict):
        guard()
        action = payload.get("action", "")
        return await on_sim(lambda _w: host.control(action, payload.get("value"), payload.get("config")))

    @app.post("/api/config")
    async def config(payload: dict):
        guard()
        return {"applied": await on_sim(lambda w: api.apply_config(w, payload))}

    @app.post("/api/spawn")
    async def spawn(payload: dict):
        guard()
        kind = str(payload.get("kind", "algae"))
        x, y = float(payload.get("x", 0.0)), float(payload.get("y", 0.0))
        count = int(payload.get("count", 1))
        return await on_sim(lambda w: api.spawn(w, kind, x, y, count))

    @app.post("/api/nutrients")
    async def nutrients(payload: dict):
        guard()
        return await on_sim(lambda w: api.nutrient_pulse(w, float(payload.get("amount", 0.0))))

    @app.get("/api/organism/{org_id}")
    async def organism(org_id: int):
        data = await on_sim(lambda w: api.organism_detail(w, org_id))
        if data is None:
            raise HTTPException(404, "organism not found (it may have died)")
        return data

    @app.get("/api/species")
    async def species(alive: bool = False):
        return await on_sim(lambda w: api.species_list(w, alive_only=alive))

    @app.get("/api/phylogeny")
    async def phylogeny(min_peak: int = 3):
        return await on_sim(lambda w: api.phylogeny(w, min_peak=min_peak))

    @app.get("/api/timeline")
    async def timeline():
        return await on_sim(lambda w: host.history.info(w))

    @app.get("/api/timeline/export")
    async def timeline_export():
        data = await on_sim(lambda w: host.history.export_json())
        return Response(
            data,
            media_type="application/json",
            headers={"Content-Disposition":
                     'attachment; filename="lifesynth-history.json"'},
        )

    @app.get("/api/history")
    async def history(since: int = -1, limit: int = 2000):
        return await on_sim(lambda w: api.history(w, since, limit))

    @app.get("/api/events")
    async def events(since: int = 0):
        return await on_sim(lambda w: api.events(w, since))

    # ---------------------------------------------------------------- Gene Lab (systems biology)
    @app.get("/api/vcell/info")
    async def vcell_info():
        return await asyncio.to_thread(api.vcell_info)

    @app.post("/api/vcell/simulate")
    async def vcell_simulate(payload: dict):
        # Pure computation on its own thread: the world keeps ticking meanwhile.
        try:
            return await asyncio.to_thread(api.vcell_simulate, payload)
        except (ValueError, KeyError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/vcell/release")
    async def vcell_release(payload: dict):
        guard()
        try:
            prepared = await asyncio.to_thread(api.prepare_release, payload)
        except (ValueError, KeyError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return await on_sim(lambda w: api.release_strain(w, payload, prepared))

    @app.get("/api/strains")
    async def strains():
        return await on_sim(api.strains)

    @app.get("/api/snapshot")
    async def snapshot_get():
        def save(w: World) -> tuple[bytes, int]:
            buf = io.BytesIO()
            w.save(buf)
            return buf.getvalue(), w.tick

        data, tick = await on_sim(save)
        return Response(data, media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="lifesynth-tick{tick}.npz"'})

    @app.post("/api/snapshot")
    async def snapshot_post(request: Request):
        guard()
        body = await request.body()
        if len(body) > MAX_SNAPSHOT_BYTES:
            raise HTTPException(413, "snapshot too large")
        try:
            world = await asyncio.to_thread(World.load, io.BytesIO(body))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"could not load snapshot: {exc}") from exc

        def swap(_w: World) -> dict:
            host.world = world
            host.history.reset(host.world)
            host._publish()
            return {"tick": world.tick, "population": len(world.orgs)}

        return await on_sim(swap)

    @app.websocket("/ws")
    async def ws_world(socket: WebSocket):
        await socket.accept()
        try:
            hello = await on_sim(api.describe)
            await socket.send_json({"type": "hello", "readonly": host.readonly, **hello})
            last = -1
            while True:
                if host.frame_seq != last:
                    last = host.frame_seq
                    await socket.send_bytes(host.frame)
                await asyncio.sleep(0.5 / host.frame_hz)
        except (WebSocketDisconnect, RuntimeError):
            return

    @app.websocket("/ws/lab")
    async def ws_lab(socket: WebSocket):
        q = socket.query_params
        try:
            lab = Lab(q.get("mode", "lenia"), q.get("preset") or None, int(q.get("size", 128)),
                      int(q.get("seed", 0)))
        except ValueError as exc:
            await socket.close(code=1008, reason=str(exc))
            return
        await socket.accept()
        steps_per_frame, paused = 1, False
        try:
            while True:
                try:
                    msg = await asyncio.wait_for(socket.receive_json(), timeout=1 / 30)
                except asyncio.TimeoutError:
                    msg = None
                if msg:
                    cmd = msg.get("cmd")
                    if cmd == "reset":
                        if msg.get("mode") and msg["mode"] != lab.mode:
                            lab = Lab(msg["mode"], msg.get("preset"), lab.size)
                        else:
                            lab.reset(msg.get("preset", lab.preset))
                    elif cmd == "stamp":
                        lab.stamp(float(msg.get("x", 0.5)), float(msg.get("y", 0.5)), msg.get("kind", "auto"))
                    elif cmd == "params":
                        lab.set_params(msg.get("params", {}))
                    elif cmd == "speed":
                        steps_per_frame = max(1, min(int(msg.get("value", 1)), 16))
                    elif cmd == "pause":
                        paused = bool(msg.get("value", not paused))
                if not paused:
                    await asyncio.to_thread(lab.step, steps_per_frame)
                await socket.send_bytes(lab_frame(lab, {"paused": paused, "speed": steps_per_frame}))
        except (WebSocketDisconnect, RuntimeError):
            return

    @app.exception_handler(ValueError)
    async def value_error(_request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    static_dir = static_dir if static_dir is not None else _default_static()
    if static_dir is not None and Path(static_dir).exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="frontend")
    else:
        @app.get("/")
        async def root():
            return {"name": "Lifesynth Cell", "version": __version__,
                    "hint": "Build the frontend (cd frontend && npm run build) or run `npm run dev`."}

    return app
