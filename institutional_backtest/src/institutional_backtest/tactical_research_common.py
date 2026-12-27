from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from .analytics import performance_metrics
from .engines import EngineResult


def verify_prior_trial_count(
    results_path: Path,
    expected: int,
    current_batch: str,
) -> None:
    ledger_path = results_path / "research_ledger.json"
    if not ledger_path.exists():
        raise FileNotFoundError("global research ledger is required before new research")
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    actual = int(ledger["global_nonbaseline_trial_count"])
    batches = ledger.get("batches", [])
    batch_names = [str(batch["name"]) for batch in batches]
    if current_batch in batch_names:
        current_index = batch_names.index(current_batch)
        comparable = sum(
            int(batch["candidate_trials"]) for batch in batches[:current_index]
        )
    else:
        comparable = sum(int(batch["candidate_trials"]) for batch in batches)
        if not batches:
            comparable = actual
    if comparable != expected:
        raise ValueError(
            f"prior global trial count mismatch: config={expected}, ledger_prior={comparable}"
        )


def annual_turnover(targets: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    held = targets.ffill().fillna(0.0).loc[start:end]
    return float(held.diff().abs().sum(axis=1).mean() * 252)


def average_cash_weight(
    targets: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> float:
    held = targets.ffill().fillna(0.0).loc[start:end]
    return float((1.0 - held.sum(axis=1)).mean())


def period_metrics(result: EngineResult, start: pd.Timestamp, end: pd.Timestamp) -> dict[str, Any]:
    return performance_metrics(result.returns.loc[start:end])


def select_by_development_only(scorecard: pd.DataFrame) -> str:
    passing = scorecard[scorecard["development_pass"]]
    pool = passing if not passing.empty else scorecard
    return str(
        pool.sort_values(
            ["development_sharpe_25bps", "development_annual_turnover"],
            ascending=[False, True],
        ).index[0]
    )


def passes_development(row: pd.Series, gates: dict[str, Any]) -> bool:
    return bool(
        row.development_sharpe_25bps >= float(gates["min_sharpe_25bps"])
        and row.development_capm_annual_alpha_25bps >= float(gates["min_annual_capm_alpha"])
        and row.development_capm_alpha_bh_q
        <= float(gates["max_capm_alpha_bh_q_value"])
        and row.development_capm_alpha_global_bonferroni_p
        <= float(gates["max_global_bonferroni_p"])
        and row.development_max_drawdown_10bps
        >= -float(gates["max_drawdown_pct_10bps"]) / 100.0
        and row.development_annual_turnover <= float(gates["max_annual_turnover"])
    )


def passes_holdout(
    row: pd.Series,
    prefix: str,
    gates: dict[str, Any],
    *,
    require_positive_alpha: bool = False,
) -> bool:
    alpha_pass = True
    if require_positive_alpha:
        alpha_pass = bool(
            row[f"{prefix}_capm_annual_alpha_10bps"]
            >= float(gates["min_annual_capm_alpha"])
        )
    return bool(
        row[f"{prefix}_sharpe_10bps"] >= float(gates["min_sharpe_10bps"])
        and row[f"{prefix}_cagr_10bps"] >= float(gates["min_cagr_10bps"])
        and alpha_pass
        and row[f"{prefix}_max_drawdown_10bps"]
        >= -float(gates["max_drawdown_pct_10bps"]) / 100.0
    )
