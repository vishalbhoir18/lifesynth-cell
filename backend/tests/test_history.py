import base64
import io
import json

import pytest
from conftest import small_config

from lifesynth.history import RunHistory
from lifesynth.server import SimulationHost
from lifesynth.world import World


def run(world, history, ticks):
    for _ in range(ticks):
        world.step()
        history.record(world)
    return world


def fingerprint(world):
    buffer = io.BytesIO()
    world.save(buffer)
    return buffer.getvalue()


def test_rewind_replays_exactly():
    world = World(small_config())
    history = RunHistory(interval=5, max_snapshots=10)
    history.reset(world)
    run(world, history, 10)
    expected = fingerprint(world)
    run(world, history, 10)
    restored = history.rewind(10)
    assert restored.tick == 10
    assert fingerprint(restored) == expected
    run(restored, history, 10)
    assert fingerprint(restored) == fingerprint(world)


def test_fork_diverges_from_same_snapshot():
    world = World(small_config())
    history = RunHistory(interval=5, max_snapshots=10)
    history.reset(world)
    run(world, history, 10)
    replay = history.rewind(10)
    run(replay, history, 10)
    forked = history.fork(10, seed=987654321)
    assert forked.tick == 10
    assert forked.cfg.seed == 987654321
    run(forked, history, 10)
    assert fingerprint(forked) != fingerprint(replay)


def test_history_is_bounded_and_exportable():
    world = World(small_config())
    history = RunHistory(interval=2, max_snapshots=3)
    history.reset(world)
    run(world, history, 12)
    info = history.info(world)
    assert [item["tick"] for item in info["snapshots"]] == [8, 10, 12]
    assert info["earliest_tick"] == 8
    assert info["current_tick"] == 12
    with pytest.raises(ValueError, match="before the earliest"):
        history.rewind(0)
    exported = json.loads(history.export_json())
    assert exported["format"] == "lifesynth-history"
    assert exported["version"] == 1
    assert len(exported["snapshots"]) == 3
    restored = World.load(
        io.BytesIO(base64.b64decode(exported["snapshots"][-1]["data"]))
    )
    assert restored.tick == 12


def test_host_control_rewind_and_fork():
    host = SimulationHost(config=small_config())
    host.history = RunHistory(interval=2, max_snapshots=10)
    host.history.reset(host.world)
    host.control("step", 6)
    assert [item["tick"] for item in host.history.info()["snapshots"]] == [0, 6]
    result = host.control("rewind", 0)
    assert result["tick"] == 0
    assert result["timeline"]["latest_tick"] == 0
    host.control("step", 4)
    result = host.control("fork", 0, {"seed": 424242})
    assert result["tick"] == 0
    assert host.world.cfg.seed == 424242
