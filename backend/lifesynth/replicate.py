"""Parallel replicate experiments with summary and timeseries statistics."""

from __future__ import annotations

import csv
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .config import WorldConfig


@dataclass
class RunResult:
    """The history returned by one seed under one condition."""

    seed: int
    condition: str
    history: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def parse_seeds(spec: str) -> list[int]:
    """Parse seeds such as ``7``, ``1,3,5`` or ``1..20,25``."""
    seeds: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            raise ValueError("seed list contains an empty item")
        if ".." in part:
            start_text, _, end_text = part.partition("..")
            try:
                start, end = int(start_text), int(end_text)
            except ValueError as exc:
                raise ValueError(f"invalid seed range: {part!r}") from exc
            if end < start:
                raise ValueError(f"seed range must increase: {part!r}")
            seeds.extend(range(start, end + 1))
        else:
            try:
                seeds.append(int(part))
            except ValueError as exc:
                raise ValueError(f"invalid seed: {part!r}") from exc
    if not seeds:
        raise ValueError("at least one seed is required")
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must not contain duplicates")
    return seeds


def flatten_sample(sample: dict[str, Any]) -> dict[str, float]:
    """Return every numeric history metric under a flat CSV friendly name."""
    metrics: dict[str, float] = {}
    for key, value in sample.items():
        if key == "tick":
            continue
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            metrics[key] = float(value)
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                if isinstance(item, (int, float)) and not isinstance(item, bool):
                    metrics[f"{key}_{index}"] = float(item)
        elif isinstance(value, dict):
            for subkey in sorted(value, key=_sort_key):
                item = value[subkey]
                if isinstance(item, (int, float)) and not isinstance(item, bool):
                    metrics[f"{key}_{subkey}"] = float(item)
    return metrics


def _sort_key(value: Any) -> tuple[int, float, str]:
    try:
        return (0, float(value), "")
    except (TypeError, ValueError):
        return (1, 0.0, str(value))


def _metric_names(results: Iterable[RunResult]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for result in results:
        for sample in result.history:
            for name in flatten_sample(sample):
                if name not in seen:
                    seen.add(name)
                    names.append(name)
    return names


def _run_one(payload: dict[str, Any]) -> RunResult:
    seed = int(payload["seed"])
    condition = str(payload["condition"])
    try:
        from .world import World

        config = WorldConfig(**payload["config"])
        config.seed = seed
        world = World(config)
        # History is capped for the live UI. Replicates need every sample,
        # even when a long run uses a short sampling interval.
        world.history = []
        world.step(int(payload["ticks"]))
        history = list(world.history)
        if not history or history[-1].get("tick") != world.tick:
            world._sample_stats()
            history = list(world.history)
        return RunResult(seed=seed, condition=condition, history=history)
    except Exception as exc:  # A failed seed must not lose the other seeds.
        return RunResult(
            seed=seed,
            condition=condition,
            error=f"{type(exc).__name__}: {exc}",
        )


def collect_results(
    seeds: list[int],
    ticks: int,
    jobs: int,
    treatment: WorldConfig,
    control: WorldConfig | None = None,
) -> list[RunResult]:
    """Run every seed and condition in worker processes."""
    conditions = [("treatment", treatment)]
    if control is not None:
        conditions.append(("control", control))
    payloads = [
        {
            "seed": seed,
            "condition": condition,
            "config": config.to_dict(),
            "ticks": ticks,
        }
        for condition, config in conditions
        for seed in seeds
    ]
    results: dict[tuple[str, int], RunResult] = {}
    workers = max(1, min(jobs, len(payloads)))
    with ProcessPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_run_one, payload): payload for payload in payloads}
        for future in as_completed(futures):
            payload = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # Worker process failure.
                result = RunResult(
                    seed=int(payload["seed"]),
                    condition=str(payload["condition"]),
                    error=f"{type(exc).__name__}: {exc}",
                )
            results[(result.condition, result.seed)] = result
    return [
        results[(condition, seed)]
        for condition, _config in conditions
        for seed in seeds
    ]


def _by_condition(results: list[RunResult], condition: str) -> dict[int, RunResult]:
    return {result.seed: result for result in results if result.condition == condition}


def summary_rows(
    seeds: list[int], results: list[RunResult], *, control: bool
) -> tuple[list[str], list[dict[str, Any]]]:
    metrics = _metric_names(results)
    treatment = _by_condition(results, "treatment")
    controls = _by_condition(results, "control")
    if control:
        fields = ["seed", "status", "error"]
        for prefix in ("treatment", "control", "delta"):
            fields.extend(f"{prefix}_{metric}" for metric in metrics)
    else:
        fields = ["seed", "status", "error", *metrics]
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        treat = treatment[seed]
        row: dict[str, Any] = {"seed": seed}
        errors: list[str] = []
        if treat.error:
            errors.append(f"treatment: {treat.error}" if control else treat.error)
        treat_metrics = flatten_sample(treat.history[-1]) if treat.history else {}
        if control:
            ctrl = controls[seed]
            if ctrl.error:
                errors.append(f"control: {ctrl.error}")
            control_metrics = flatten_sample(ctrl.history[-1]) if ctrl.history else {}
            for metric in metrics:
                if metric in treat_metrics:
                    row[f"treatment_{metric}"] = treat_metrics[metric]
                if metric in control_metrics:
                    row[f"control_{metric}"] = control_metrics[metric]
                if metric in treat_metrics and metric in control_metrics:
                    row[f"delta_{metric}"] = treat_metrics[metric] - control_metrics[metric]
        else:
            row.update(treat_metrics)
        row["status"] = "failed" if errors else "ok"
        row["error"] = "; ".join(errors)
        rows.append(row)
    return fields, rows


def _mean_sd(values: list[float]) -> tuple[float | str, float | str]:
    if not values:
        return "", ""
    if len(values) == 1:
        return values[0], 0.0
    return statistics.fmean(values), statistics.stdev(values)


def _samples_by_tick(results: Iterable[RunResult]) -> dict[int, dict[int, dict[str, float]]]:
    by_tick: dict[int, dict[int, dict[str, float]]] = {}
    for result in results:
        if not result.ok:
            continue
        for sample in result.history:
            tick = int(sample["tick"])
            by_tick.setdefault(tick, {})[result.seed] = flatten_sample(sample)
    return by_tick


def timeseries_rows(
    results: list[RunResult], *, control: bool
) -> tuple[list[str], list[dict[str, Any]]]:
    metrics = _metric_names(results)
    treatment = _samples_by_tick(
        result for result in results if result.condition == "treatment"
    )
    controls = _samples_by_tick(
        result for result in results if result.condition == "control"
    )
    prefixes = ("treatment", "control", "delta") if control else ("",)
    fields = ["tick"]
    for prefix in prefixes:
        stem = f"{prefix}_" if prefix else ""
        for metric in metrics:
            fields.extend((f"{stem}{metric}_mean", f"{stem}{metric}_sd"))
    rows: list[dict[str, Any]] = []
    for tick in sorted(set(treatment) | set(controls)):
        row: dict[str, Any] = {"tick": tick}
        treat_at_tick = treatment.get(tick, {})
        control_at_tick = controls.get(tick, {})
        for metric in metrics:
            treat_values = [
                sample[metric] for sample in treat_at_tick.values() if metric in sample
            ]
            if control:
                control_values = [
                    sample[metric]
                    for sample in control_at_tick.values()
                    if metric in sample
                ]
                delta_values = [
                    treat_at_tick[seed][metric] - control_at_tick[seed][metric]
                    for seed in sorted(set(treat_at_tick) & set(control_at_tick))
                    if metric in treat_at_tick[seed] and metric in control_at_tick[seed]
                ]
                grouped = (
                    ("treatment", treat_values),
                    ("control", control_values),
                    ("delta", delta_values),
                )
            else:
                grouped = (("", treat_values),)
            for prefix, values in grouped:
                stem = f"{prefix}_" if prefix else ""
                mean, sd = _mean_sd(values)
                row[f"{stem}{metric}_mean"] = mean
                row[f"{stem}{metric}_sd"] = sd
        rows.append(row)
    return fields, rows


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(
    out: Path, seeds: list[int], results: list[RunResult], *, control: bool
) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "summary.csv"
    timeseries_path = out / "timeseries.csv"
    fields, rows = summary_rows(seeds, results, control=control)
    _write_csv(summary_path, fields, rows)
    fields, rows = timeseries_rows(results, control=control)
    _write_csv(timeseries_path, fields, rows)
    return summary_path, timeseries_path


def run_replicates(
    *,
    seeds: list[int],
    ticks: int,
    jobs: int,
    out: Path,
    treatment: WorldConfig,
    control: WorldConfig | None = None,
) -> int:
    """Run replicates, write both CSV files and report any failed seed."""
    results = collect_results(seeds, ticks, jobs, treatment, control)
    summary_path, timeseries_path = write_outputs(
        out, seeds, results, control=control is not None
    )
    failures = [result for result in results if not result.ok]
    for result in failures:
        label = f"seed {result.seed}"
        if control is not None:
            label += f" ({result.condition})"
        print(f"failed {label}: {result.error}", file=sys.stderr)
    succeeded = len(results) - len(failures)
    print(
        f"replicates: {succeeded}/{len(results)} runs succeeded; "
        f"wrote {summary_path} and {timeseries_path}"
    )
    return 1 if failures else 0
