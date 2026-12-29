"""Offline research decisions. No execution or candidate selection."""
import argparse
from forward import check
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "next_wave/integration"
PINS = {
    HERE / "preregistration.json": "aa9ebb7620afd2877fc9817644df36a7e4570f0c9308d9c070c2e52a537a8403",
    ROOT / "alpha_acceptance_contract.yaml": "8471d10228fe84fb38d566af232ff58f09bb59a2931f8829bf0c2ce950443a75",
    OLD / "review.py": "d00ea6c6845049658d6899778de4e4dce06fc8915f47616d34e75c659af06db9",
    OLD / "ledger.json": "e1b82822b2f77da0447323d541ee655741b0c01a295b88f908e8bd67cfa2d335",
}


def verify(path, expected):
    if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"changed evidence: {path.name}")


def baseline():
    for path, expected in PINS.items():
        verify(path, expected)
    actual = subprocess.check_output([sys.executable, "-B", str(OLD / "review.py"), "--complete"])
    if actual != (OLD / "ledger.json").read_bytes():
        raise ValueError("historical drift")
    return json.loads(actual)


def adjust(values, total):
    """Missing tests occupy a slot but receive no reported p-value."""
    n = len(values)
    if type(total) is not int or total < max(49, n):
        raise ValueError("invalid denominator")
    observed = [(p, i) for i, p in enumerate(values) if p is not None]
    if any(type(p) not in (float, int) or not 0 <= p <= 1 for p, _ in observed):
        raise ValueError("invalid p")
    result = [None] * n
    q = 1
    for rank, (p, i) in reversed(list(enumerate(sorted(observed), 1))):
        q = min(q, p * n / rank)
        result[i] = (q, min(1, p * total))
    return result


BOUNDS = {
    "INFERENCE": {"pbo": (0, .5), "oos_loss_probability": (0, .5),
                  "net_sharpe": (.5, math.inf), "stress25_sharpe": (0, math.inf),
                  "drawdown_pct": (0, 25)},
    "EXECUTION": {"daily_corr": (.98, 1), "equity_gap_pct": (0, 3), "rejects": (0, 0)},
    "FORWARD": {"days": (252, math.inf), "forward_return": (0, math.inf),
                "forward_sharpe": (.5, math.inf), "forward_stress25": (0, math.inf),
                "forward_drawdown_pct": (0, 25)},
}


def decide(market, previous, facts, adjusted=None, *, forward=None, custody=None):
    """Internal policy projection for reviewer-verified facts only. Never grants capital."""
    verify(HERE / "preregistration.json", PINS[HERE / "preregistration.json"])
    policy = json.loads((HERE / "preregistration.json").read_bytes())
    gates = policy["ordered_gates"]
    if market not in ("US", "CN") or previous not in {
        "rejected", "insufficient", "blocked", "exploratory", "diagnostic", "registered"
    }:
        raise ValueError("unknown scope")
    if market == "CN":
        gates["EXECUTION"].extend(policy["CN"])
    matrix = {}
    for stage, fields in gates.items():
        missing = [k for k in fields if k not in facts]
        failed = [k for k in fields if k in facts and facts[k] is not True]
        for k, (lo, hi) in BOUNDS.get(stage, {}).items():
            x = facts.get(k)
            if x is None:
                missing.append(k)
            elif (type(x) not in (int, float) or not math.isfinite(x) or not lo <= x <= hi
                  or (k in ("days", "rejects") and type(x) is not int)):
                failed.append(k)
        if stage == "FORWARD":
            if forward is None:
                missing.append("session_chain")
            elif not check(forward, market, facts.get("days"), custody):
                failed.append("session_chain")
        if stage == "INFERENCE":
            if adjusted is None:
                missing.append("adjusted_p")
            elif len(adjusted) != 2 or not all(type(x) in (int, float) and 0 <= x < .05
                                               for x in adjusted):
                failed.append("adjusted_p")
        matrix[stage] = dict(score="FAIL" if failed else "UNKNOWN" if missing else "PASS",
                             missing=missing, failed=failed)
    state = "MANUAL_REVIEW_ONLY"
    path = ["REGISTERED"]
    for stage, score in matrix.items():
        if score["score"] != "PASS":
            state = ("VETO_" if score["failed"] else "PAUSE_") + stage
            break
        path.append(stage)
    if previous in ("diagnostic", "rejected"):
        state = "DIAGNOSTIC_ONLY" if previous == "diagnostic" else "CLOSED"
        path = ["ARCHIVED"]
    return dict(state=state, path=path + [state], matrix=matrix, alpha_found=False, capital=0)


def snapshot(day):
    old = baseline()
    rows = []
    for market, batch in old["markets"].items():
        for row in batch:
            role = row["role"]
            # Only direct evidence is mapped. Unverified criteria remain unknown.
            facts = {"all_trials_counted": True, "development_only": True,
                     "holdout_veto": True, "independent_sample": False,
                     "new_sessions": False, "days": 0}
            if role.startswith("04"):
                facts["known_at_close"] = False
            if role.startswith(("08", "09")):
                facts["coverage_threshold"] = False
            p = adjust([row.get("raw_p")], old["global_registered_trials"])[0]
            rows.append(dict(market=market, role=role, id=row["id"], prior=row["status"],
                             evidence=row["limitations"], adjusted_p=p,
                             **decide(market, row["status"], facts, p)))
    return dict(as_of_utc=day.isoformat(), scope="Wave 9 baseline only", historical_trials=49,
                historical_survivors=0, verified_prospective_days=0, wave10_status="RESEARCH_ONLY_SEE_GLOBAL_LEDGER",
                capital=0, alpha_found=False, rows=rows)


def markdown(report):
    lines = ["# " + report["as_of_utc"] + " UTC · 基线复核",
             "", "历史 49 项，幸存 0。新前瞻交易日 0。资本 0。第十批最终复核见 REPORT.md。", "",
             "|市场|角色|状态|数据|设计|推断|执行|风险|前瞻|",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in report["rows"]:
        lines.append("|" + "|".join([r["market"], r["role"], r["state"]] +
                                    [s["score"] for s in r["matrix"].values()]) + "|")
    lines += ["", "UNKNOWN 为缺证，FAIL 为至少一项不满足。各列独立显示，未进入的阶段不计通过。",
              "原始裁决不变。允许的补证任务见 REVIEW.md，逐项未满足字段见 audit.json。"]
    return "\n".join(lines)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--markdown", action="store_true")
    cli.add_argument("--day", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    args = cli.parse_args()
    report = snapshot(args.day)
    print(markdown(report) if args.markdown else json.dumps(report, indent=2, allow_nan=False))
