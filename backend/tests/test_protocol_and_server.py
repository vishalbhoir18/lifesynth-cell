import io

import numpy as np
import pytest
from conftest import small_config
from fastapi.testclient import TestClient

from lifesynth import World, api
from lifesynth.protocol import decode, encode, world_frame
from lifesynth.server import SimulationHost, create_app


def test_encode_decode_round_trip():
    a = np.arange(12, dtype=np.float32).reshape(3, 4)
    b = np.array([1, 2, 3], np.uint8)  # odd length exercises padding
    header, sections = decode(encode({"hello": 1}, {"a": a, "b": b}))
    assert header["hello"] == 1
    assert np.array_equal(sections["a"], a) and np.array_equal(sections["b"], b)


def test_world_frame_is_consistent(world):
    world.step(20)
    header, s = decode(world_frame(world, fields=True))
    assert header["population"] == len(world.orgs)
    assert s["orgs"].shape == (len(world.orgs), 7)
    assert s["cells"].shape[0] == s["cell_org"].shape[0] == int(world.orgs.n_cells.sum())
    assert s["cell_org"].max() < len(world.orgs)
    assert s["nutrients"].shape == (world.env.G, world.env.G)


def test_api_spawn_conserves_biomass(world):
    before = world.total_biomass()
    api.spawn(world, "hunter", 10, 10, count=3)
    api.spawn(world, "algae", -10, 5, count=5)
    assert world.total_biomass() == pytest.approx(before, rel=1e-9)
    api.nutrient_pulse(world, 500)
    assert world.total_biomass() == pytest.approx(world.expected_biomass, rel=1e-9)


def test_organism_detail(world):
    world.step(5)
    detail = api.organism_detail(world, int(world.orgs.id[0]))
    assert detail["id"] == int(world.orgs.id[0])
    assert len(detail["brain"]["w_ih"]) == 12
    assert detail["species"]["name"]
    assert api.organism_detail(world, -42) is None


@pytest.fixture
def client():
    host = SimulationHost(config=small_config())
    app = create_app(host, static_dir=None, start_thread=False)
    with TestClient(app) as c:
        yield c


def test_http_endpoints(client):
    info = client.get("/api/info").json()
    assert len(info["cell_types"]) == 7 and info["brain"]["inputs"]
    assert client.post("/api/control", json={"action": "step", "value": 5}).json()["tick"] == 5
    assert client.post("/api/config", json={"temperature": 25}).json()["applied"] == {"temperature": 25.0}
    assert client.post("/api/config", json={"dish_radius": 10}).status_code == 403  # not live-tunable
    assert client.post("/api/spawn", json={"kind": "grazer", "x": 0, "y": 0, "count": 2}).json()["spawned"] == 2
    assert client.post("/api/spawn", json={"kind": "dragon"}).status_code == 400
    state = client.get("/api/state").json()
    assert state["tick"] == 5
    assert isinstance(client.get("/api/phylogeny").json()["nodes"], list)
    assert client.get("/api/organism/999999").status_code == 404


def test_snapshot_endpoints(client):
    client.post("/api/control", json={"action": "step", "value": 10})
    data = client.get("/api/snapshot").content
    w = World.load(io.BytesIO(data))
    assert w.tick == 10
    assert client.post("/api/snapshot", content=b"garbage").status_code == 400
    assert client.post("/api/snapshot", content=data).json()["tick"] == 10


def test_websockets(client):
    with client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "hello"
        header, sections = decode(ws.receive_bytes())
        assert header["type"] == "frame" and "cells" in sections
    with client.websocket_connect("/ws/lab?mode=life&preset=glider_fleet&size=64") as ws:
        header, sections = decode(ws.receive_bytes())
        assert header["mode"] == "life" and sections["grid"].shape == (64, 64)
        ws.send_json({"cmd": "reset", "mode": "lenia", "preset": "orbium"})
        for _ in range(3):
            header, _ = decode(ws.receive_bytes())
        assert header["mode"] == "lenia"


def test_readonly_server_blocks_changes():
    host = SimulationHost(config=small_config(), readonly=True)
    with TestClient(create_app(host, static_dir=None, start_thread=False)) as c:
        assert c.post("/api/control", json={"action": "pause"}).status_code == 403
        assert c.post("/api/spawn", json={"kind": "algae"}).status_code == 403
        assert c.get("/api/state").status_code == 200
