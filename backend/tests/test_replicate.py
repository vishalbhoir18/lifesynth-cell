import csv
import json

import pytest

from lifesynth.cli import main
from lifesynth.replicate import (
    RunResult,
    parse_seeds,
    summary_rows,
    timeseries_rows,
)

SMALL_CONFIG = {
    "grid_size": 48,
    "dish_radius": 70.0,
    "total_biomass": 3000.0,
    "initial_organisms": 40,
    "initial_algae": 200,
    "max_organisms": 400,
    "max_food": 1200,
}


def test_parse_seeds_ranges_and_lists():
    assert parse_seeds("1..3,7") == [1, 2, 3, 7]
    assert parse_seeds("4") == [4]
    with pytest.raises(ValueError, match="duplicates"):
        parse_seeds("1..2,2")
    with pytest.raises(ValueError, match="must increase"):
        parse_seeds("3..1")


def test_failed_seed_is_kept_in_summary():
    results = [
        RunResult(1, "treatment", [{"tick": 30, "population": 10}]),
        RunResult(2, "treatment", error="RuntimeError: boom"),
    ]
    fields, rows = summary_rows([1, 2], results, control=False)
    assert fields[:3] == ["seed", "status", "error"]
    assert rows[0]["status"] == "ok"
    assert rows[1]["status"] == "failed"
    assert rows[1]["error"] == "RuntimeError: boom"


def test_timeseries_mean_and_sample_sd():
    results = [
        RunResult(1, "treatment", [{"tick": 30, "population": 10}]),
        RunResult(2, "treatment", [{"tick": 30, "population": 14}]),
    ]
    _fields, rows = timeseries_rows(results, control=False)
    assert rows == [
        {"tick": 30, "population_mean": 12.0, "population_sd": pytest.approx(2.8284271247461903)}
    ]


def test_control_summary_has_paired_delta():
    results = [
        RunResult(1, "treatment", [{"tick": 30, "population": 15}]),
        RunResult(1, "control", [{"tick": 30, "population": 10}]),
    ]
    _fields, rows = summary_rows([1], results, control=True)
    assert rows[0]["treatment_population"] == 15.0
    assert rows[0]["control_population"] == 10.0
    assert rows[0]["delta_population"] == 5.0


def test_replicate_two_seeds_is_deterministic(tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps(SMALL_CONFIG), encoding="utf-8")
    outputs = []
    for name in ("first", "second"):
        out = tmp_path / name
        code = main(
            [
                "replicate",
                "--config",
                str(config),
                "--seeds",
                "1..2",
                "--ticks",
                "60",
                "--jobs",
                "2",
                "--stats-interval",
                "30",
                "--out",
                str(out),
            ]
        )
        assert code == 0
        outputs.append(out)
    for filename in ("summary.csv", "timeseries.csv"):
        assert (outputs[0] / filename).read_bytes() == (outputs[1] / filename).read_bytes()
    with (outputs[0] / "summary.csv").open(newline="", encoding="utf-8") as handle:
        summary = list(csv.DictReader(handle))
    assert [row["seed"] for row in summary] == ["1", "2"]
    assert {row["status"] for row in summary} == {"ok"}
    assert "mean_cells" in summary[0]
    assert "multicellular_frac" in summary[0]
    with (outputs[0] / "timeseries.csv").open(newline="", encoding="utf-8") as handle:
        timeseries = list(csv.DictReader(handle))
    assert [row["tick"] for row in timeseries] == ["30", "60"]
    assert "population_mean" in timeseries[0]
    assert "population_sd" in timeseries[0]


def test_replicate_reports_failed_seed_and_writes_outputs(tmp_path, capsys):
    out = tmp_path / "failed"
    code = main(
        [
            "replicate",
            "--seeds",
            "1",
            "--ticks",
            "1",
            "--jobs",
            "1",
            "--set",
            "grid_size=0",
            "--out",
            str(out),
        ]
    )
    assert code == 1
    assert "failed seed 1" in capsys.readouterr().err
    with (out / "summary.csv").open(newline="", encoding="utf-8") as handle:
        summary = list(csv.DictReader(handle))
    assert summary[0]["status"] == "failed"
    assert summary[0]["error"]
    assert (out / "timeseries.csv").exists()
