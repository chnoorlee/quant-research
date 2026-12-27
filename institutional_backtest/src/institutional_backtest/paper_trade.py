from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .config import load_config, resolve_paths
from .data import download_market_data
from .factors import SignalBundle, build_signals


def _load_protocol(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        protocol = yaml.safe_load(handle)
    if protocol["protocol"]["status"] != "frozen_not_started":
        raise ValueError("paper protocol must be frozen_not_started before initialization")
    if len(protocol["arms"]) != 2:
        raise ValueError("prospective A/B protocol requires exactly two arms")
    return protocol


def _arm_config(base: dict[str, Any], protocol: dict[str, Any], arm: str) -> dict[str, Any]:
    config = copy.deepcopy(base)
    shared = protocol["shared_contract"]
    strategy_keys = {
        "factors",
        "factor_rebalance_bars",
        "portfolio_rebalance_bars",
        "tail_fraction",
        "rank_exit_fraction",
        "gross_exposure",
    }
    config["strategy"].update({key: shared[key] for key in strategy_keys})
    config["strategy"].update(protocol["arms"][arm])
    config["execution"]["signal_time"] = shared["signal_time"]
    config["execution"]["fill_time"] = shared["fill_time"]
    return config


def _next_target(bundle: SignalBundle, last_date: pd.Timestamp) -> tuple[pd.Series, bool]:
    current = bundle.execution_targets.ffill().loc[last_date]
    pending = bundle.signal_targets.loc[last_date]
    has_pending_rebalance = bool(pending.notna().any())
    target = pending if has_pending_rebalance else current
    if target.isna().any():
        raise RuntimeError("paper target is incomplete")
    return target.astype(float), has_pending_rebalance


def initialize_paper_snapshot(
    base_config_path: str | Path, protocol_path: str | Path
) -> dict[str, Any]:
    base_config = load_config(base_config_path)
    protocol = _load_protocol(protocol_path)
    paths = resolve_paths(base_config_path, base_config)
    data = download_market_data(base_config, paths.cache, refresh=False)
    last_date = data.close.index.max()
    estimated_session = last_date + pd.offsets.BDay(1)
    created_at = datetime.now(timezone.utc)
    market_data_age = (created_at.date() - last_date.date()).days
    output = paths.results / "paper_trade"
    output.mkdir(parents=True, exist_ok=True)
    arm_rows = []
    arm_summary = {}
    for arm in protocol["arms"]:
        config = _arm_config(base_config, protocol, arm)
        bundle = build_signals(data, config)
        target, pending = _next_target(bundle, last_date)
        if not np.isclose(float(target.sum()), 0.0, atol=1e-12):
            raise RuntimeError(f"{arm} target is not market-neutral")
        if not np.isclose(float(target.abs().sum()), float(config["strategy"]["gross_exposure"])):
            raise RuntimeError(f"{arm} target gross exposure is invalid")
        for symbol, weight in target.items():
            arm_rows.append(
                {
                    "arm": arm,
                    "as_of_close": str(last_date.date()),
                    "estimated_session_after_data": str(estimated_session.date()),
                    "instruction": (
                        "REBALANCE_AT_NEXT_OPEN" if pending else "HOLD_EXISTING_TARGET"
                    ),
                    "symbol": symbol,
                    "target_weight": float(weight),
                    "side": "long" if weight > 0 else "short" if weight < 0 else "flat",
                }
            )
        latest_weights = bundle.factor_weights.ffill().loc[last_date].dropna().to_dict()
        arm_summary[arm] = {
            "pending_rebalance_from_latest_close": pending,
            "factor_weights": {key: float(value) for key, value in latest_weights.items()},
            "long_count": int((target > 0.0).sum()),
            "short_count": int((target < 0.0).sum()),
            "net_exposure": float(target.sum()),
            "gross_exposure": float(target.abs().sum()),
        }
    targets = pd.DataFrame(arm_rows)
    targets.to_csv(output / "next_session_targets.csv", encoding="utf-8-sig", index=False)
    snapshot = {
        "status": "SNAPSHOT_ONLY_NO_ORDERS_SENT",
        "protocol_name": protocol["protocol"]["name"],
        "created_at_utc": created_at.isoformat(),
        "market_data_as_of": str(last_date.date()),
        "market_data_age_calendar_days": market_data_age,
        "estimated_session_after_data": str(estimated_session.date()),
        "exchange_calendar_validated": False,
        "order_instruction": (
            "GENERATE_ONLY_AFTER_CALENDAR_BORROW_AND_RISK_CHECKS"
            if any(summary["pending_rebalance_from_latest_close"] for summary in arm_summary.values())
            else "NONE_HOLD_EXISTING_TARGETS"
        ),
        "arms": arm_summary,
        "data_config_fingerprint": data.manifest["config_fingerprint"],
        "base_config_sha256": hashlib.sha256(Path(base_config_path).read_bytes()).hexdigest(),
        "protocol_sha256": hashlib.sha256(Path(protocol_path).read_bytes()).hexdigest(),
        "limitations": data.manifest["known_limitations"],
    }
    (output / "paper_snapshot.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest = {}
    for path in sorted(output.iterdir()):
        if path.is_file() and path.name != "artifact_manifest.json":
            manifest[path.name] = {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
    (output / "artifact_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return snapshot
