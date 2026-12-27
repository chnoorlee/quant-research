from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class RunPaths:
    root: Path
    cache: Path
    results: Path


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path).resolve()
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise ValueError("config must be a YAML mapping")
    fractions = config["validation"]
    split_sum = sum(
        float(fractions[key])
        for key in ("train_fraction", "validation_fraction", "test_fraction")
    )
    if abs(split_sum - 1.0) > 1e-12:
        raise ValueError("train/validation/test fractions must sum to 1")
    universe = config["data"]["universe"]
    if len(universe) != len(set(universe)):
        raise ValueError("data.universe contains duplicate tickers")
    strategy = config["strategy"]
    if strategy.get("factor_weighting", "maxir") not in {"maxir", "equal", "positive_icir"}:
        raise ValueError("strategy.factor_weighting must be maxir, equal, or positive_icir")
    entry = float(strategy["tail_fraction"])
    exit_fraction = float(strategy.get("rank_exit_fraction", entry))
    if not (0.0 < entry <= exit_fraction < 0.5):
        raise ValueError("tail_fraction must be >0 and rank_exit_fraction must be in [tail, 0.5)")
    return config


def resolve_paths(config_path: str | Path, config: dict[str, Any]) -> RunPaths:
    root = Path(config_path).resolve().parent
    return RunPaths(
        root=root,
        cache=root / config["data"]["cache_dir"],
        results=root / "results",
    )
