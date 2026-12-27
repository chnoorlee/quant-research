from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _require_hash(actual_path: Path, expected_hash: str, label: str) -> None:
    actual = _sha256(actual_path)
    if actual != expected_hash:
        raise RuntimeError(f"{label} hash mismatch: report is stale")


def _batch_entry(
    name: str,
    report_path: Path,
    config_path: Path,
    candidate_trials: int,
    verdict: str,
    selected: str,
    historical_survivor: bool,
) -> dict[str, Any]:
    return {
        "name": name,
        "candidate_trials": candidate_trials,
        "verdict": verdict,
        "selected_by_development_only": selected,
        "historical_survivor": historical_survivor,
        "report": str(report_path.name),
        "report_sha256": _sha256(report_path),
        "config": str(config_path.name),
        "config_sha256": _sha256(config_path),
    }


def build_research_ledger(root: str | Path) -> dict[str, Any]:
    root_path = Path(root).resolve()
    results = root_path / "results"
    extension_report_path = results / "extension_research" / "extension_report.json"
    orthogonal_report_path = results / "orthogonal_research" / "orthogonal_report.json"
    etf_report_path = results / "etf_research" / "etf_report.json"
    sector_report_path = results / "sector_research" / "sector_report.json"
    volatility_report_path = (
        results / "volatility_research" / "volatility_report.json"
    )
    positioning_report_path = (
        results / "positioning_research" / "positioning_report.json"
    )
    tailrisk_report_path = results / "tailrisk_research" / "tailrisk_report.json"
    macro_report_path = results / "macro_research" / "macro_report.json"
    extension = _read_json(extension_report_path)
    orthogonal = _read_json(orthogonal_report_path)
    etf = _read_json(etf_report_path)
    sector = _read_json(sector_report_path)
    volatility = _read_json(volatility_report_path)
    positioning = _read_json(positioning_report_path)
    tailrisk = _read_json(tailrisk_report_path)
    macro = _read_json(macro_report_path)

    extension_config = root_path / "extension_config.yaml"
    orthogonal_config = root_path / "orthogonal_config.yaml"
    etf_config = root_path / "etf_config.yaml"
    sector_config = root_path / "sector_config.yaml"
    volatility_config = root_path / "volatility_config.yaml"
    positioning_config = root_path / "positioning_config.yaml"
    tailrisk_config = root_path / "tailrisk_config.yaml"
    macro_config = root_path / "macro_config.yaml"
    _require_hash(
        extension_config,
        extension["evidence_fingerprints"]["extension_config_sha256"],
        "extension config",
    )
    _require_hash(
        orthogonal_config,
        orthogonal["evidence_fingerprints"]["protocol_sha256"],
        "orthogonal config",
    )
    _require_hash(
        etf_config,
        etf["evidence_fingerprints"]["config_sha256"],
        "ETF config",
    )
    _require_hash(
        sector_config,
        sector["evidence_fingerprints"]["config_sha256"],
        "sector config",
    )
    _require_hash(
        volatility_config,
        volatility["evidence_fingerprints"]["config_sha256"],
        "volatility config",
    )
    _require_hash(
        positioning_config,
        positioning["evidence_fingerprints"]["config_sha256"],
        "positioning config",
    )
    _require_hash(
        tailrisk_config,
        tailrisk["evidence_fingerprints"]["config_sha256"],
        "tail-risk config",
    )
    _require_hash(
        macro_config,
        macro["evidence_fingerprints"]["config_sha256"],
        "macro config",
    )

    extension_trials = int(extension["protocol"]["candidate_count"]) - 1
    orthogonal_trials = int(orthogonal["protocol"]["candidate_count"])
    etf_trials = int(etf["protocol"]["candidate_count"])
    sector_trials = int(sector["protocol"]["candidate_count"])
    volatility_trials = int(volatility["protocol"]["candidate_count"])
    positioning_trials = int(positioning["protocol"]["candidate_count"])
    tailrisk_trials = int(tailrisk["protocol"]["candidate_count"])
    macro_trials = int(macro["protocol"]["candidate_count"])
    if int(orthogonal["protocol"]["prior_nonbaseline_trials"]) != extension_trials:
        raise RuntimeError("orthogonal prior-trial count does not match extension batch")
    if int(etf["protocol"]["prior_global_trials"]) != extension_trials + orthogonal_trials:
        raise RuntimeError("ETF prior-trial count does not match preceding batches")
    if int(sector["protocol"]["prior_global_trials"]) != (
        extension_trials + orthogonal_trials + etf_trials
    ):
        raise RuntimeError("sector prior-trial count does not match preceding batches")
    if int(volatility["protocol"]["prior_global_trials"]) != (
        extension_trials + orthogonal_trials + etf_trials + sector_trials
    ):
        raise RuntimeError("volatility prior-trial count does not match preceding batches")
    if int(positioning["protocol"]["prior_global_trials"]) != (
        extension_trials
        + orthogonal_trials
        + etf_trials
        + sector_trials
        + volatility_trials
    ):
        raise RuntimeError("positioning prior-trial count does not match preceding batches")
    if int(tailrisk["protocol"]["prior_global_trials"]) != (
        extension_trials
        + orthogonal_trials
        + etf_trials
        + sector_trials
        + volatility_trials
        + positioning_trials
    ):
        raise RuntimeError("tail-risk prior-trial count does not match preceding batches")
    if int(macro["protocol"]["prior_global_trials"]) != (
        extension_trials
        + orthogonal_trials
        + etf_trials
        + sector_trials
        + volatility_trials
        + positioning_trials
        + tailrisk_trials
    ):
        raise RuntimeError("macro prior-trial count does not match preceding batches")

    batches = [
        _batch_entry(
            "cost_control_extension_v1",
            extension_report_path,
            extension_config,
            extension_trials,
            extension["verdict"],
            extension["selected_direction"],
            bool(extension["promotion_eligible"]),
        ),
        _batch_entry(
            "orthogonal_ohlcv_v2",
            orthogonal_report_path,
            orthogonal_config,
            orthogonal_trials,
            orthogonal["verdict"],
            orthogonal["selected_by_development_only"],
            bool(orthogonal["historical_survivor"]),
        ),
        _batch_entry(
            "cross_asset_etf_v1",
            etf_report_path,
            etf_config,
            etf_trials,
            etf["verdict"],
            etf["selected_by_development_only"],
            bool(etf["historical_survivor"]),
        ),
        _batch_entry(
            "sector_rotation_breadth_v1",
            sector_report_path,
            sector_config,
            sector_trials,
            sector["verdict"],
            sector["selected_by_development_only"],
            bool(sector["historical_survivor"]),
        ),
        _batch_entry(
            "vix_term_structure_timing_v1",
            volatility_report_path,
            volatility_config,
            volatility_trials,
            volatility["verdict"],
            volatility["selected_by_development_only"],
            bool(volatility["historical_survivor"]),
        ),
        _batch_entry(
            "cftc_financial_positioning_v1",
            positioning_report_path,
            positioning_config,
            positioning_trials,
            positioning["verdict"],
            positioning["selected_by_development_only"],
            bool(positioning["historical_survivor"]),
        ),
        _batch_entry(
            "cboe_skew_vvix_tailrisk_v1",
            tailrisk_report_path,
            tailrisk_config,
            tailrisk_trials,
            tailrisk["verdict"],
            tailrisk["selected_by_development_only"],
            bool(tailrisk["historical_survivor"]),
        ),
        _batch_entry(
            "fred_curve_credit_macro_v2",
            macro_report_path,
            macro_config,
            macro_trials,
            macro["verdict"],
            macro["selected_by_development_only"],
            bool(macro["historical_survivor"]),
        ),
    ]
    global_trials = sum(int(batch["candidate_trials"]) for batch in batches)
    historical_survivors = sum(bool(batch["historical_survivor"]) for batch in batches)
    contract_path = root_path / "alpha_acceptance_contract.yaml"
    ledger = {
        "status": "NO_LIVE_ALPHA_FOUND",
        "alpha_found": False,
        "global_nonbaseline_trial_count": global_trials,
        "historical_survivor_count": historical_survivors,
        "live_ready_count": 0,
        "batches": batches,
        "acceptance_contract": {
            "path": contract_path.name,
            "sha256": _sha256(contract_path),
        },
        "next_allowed_research": [
            "point-in-time single-stock universe with delisted returns and borrow history",
            "auditable continuous futures data with roll and financing ledger",
            "point-in-time macro or options data with known release timestamps",
        ],
        "forbidden_next_actions": [
            "selecting a candidate because it performed well in validation or confirmation",
            "searching more OHLCV windows on the same equity or ETF samples",
            "claiming live profitability from a historical survivor",
        ],
    }
    output = results / "research_ledger.json"
    output.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# 全局 Alpha 研究台账",
        "",
        f"- 状态：`{ledger['status']}`",
        f"- 累计非基线试验：{global_trials}",
        f"- 历史幸存者：{historical_survivors}",
        "- 可实盘 alpha：0",
        "",
        "| 批次 | 试验数 | 开发期预选 | 裁决 | 历史幸存 |",
        "|---|---:|---|---|:---:|",
    ]
    for batch in batches:
        lines.append(
            f"| {batch['name']} | {batch['candidate_trials']} | "
            f"{batch['selected_by_development_only']} | {batch['verdict']} | "
            f"{'是' if batch['historical_survivor'] else '否'} |"
        )
    lines.extend(
        [
            "",
            "下一批只能使用真正独立的数据机制；不得依据验证/确认段倒选，也不得继续在相同样本搜索 OHLCV 窗口。",
        ]
    )
    (results / "research_ledger.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ledger
