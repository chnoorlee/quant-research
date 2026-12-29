"""Frozen second-stage audit. Only public, pinned artifacts are read."""
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from intake import intake, reconcile
from review12 import HERE, ROOT, pinned, require, unique

PEERS = "8ee8d4c613c52c0a093d142e8ae4be142a2eba8ed9d903ff37bf71125e90315c"
FIXES = "aa71d8c821c87bde6a303b64ac0c15b41f54dba8e1e7b591d485605ef5a41b74"


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def verify():
    peers = json.loads(pinned(HERE/"peers.json", PEERS))
    fixes = json.loads(pinned(HERE/"integration_fixes.json", FIXES))
    folders = {}
    for name, meta in peers.items():
        folder = HERE.parent/name
        require(not folder.is_symlink(), "unsafe folder")
        files = meta["files"] | fixes.get(name, {})
        for key, sha in files.items():
            pinned(folder/key, sha)
        expected = {k: v for k, v in files.items() if k not in ("WORKER_DONE.md", "manifest.json")}
        declared = load(folder/"manifest.json")["sha256"]
        if name.startswith("02"):
            for k in ("alpha_acceptance_contract.yaml", "wave11/10_integration/candidate_ledger.json"):
                pinned(ROOT/k, declared.pop("../../"+k))
        require(expected == declared, "incomplete peer coverage " + name)
        folders[name[:2]] = folder
    return folders


def revisions(rows):
    require([r["month"] for r in rows] ==
            [f"{2019+i//12}-{1+i%12:02d}" for i in range(72)], "calendar drift")
    changed = []
    flips = []
    comparisons = 0
    for i, row in enumerate(rows):
        for lag, later in enumerate(reversed(row["history_tenths"]), 1):
            if lag > i:
                break
            original = rows[i-lag]
            first = original["change_tenths"]
            comparisons += 1
            if first != later:
                changed.append(original["month"])
            if (first > 0) != (later > 0):
                flips.append(original["month"])
    flags = [int(r["change_tenths"] > 0) for r in rows]
    rho = []
    for lag in (1, 2, 3):
        x, y = flags[:-lag], flags[lag:]
        n = len(x)
        numerator = n*sum(a*b for a, b in zip(x, y, strict=True))-sum(x)*sum(y)
        rho.append(numerator/math.sqrt(sum(x)*(n-sum(x))*sum(y)*(n-sum(y))))
    return dict(comparisons=comparisons, changes=len(changed), flips=len(flips),
                flip_months=sorted(set(flips)), effective_n=round(72/(1+2*sum(max(r, 0) for r in rho)), 6))


def blocked(item):
    require(item["status"].lower() in ("data_blocked", "blocked",
            "blocked_permission_and_prospective_coverage"), "status drift")
    for k in ("performance", "returns", "raw_p", "p_value", "adjusted_p", "net_excess"):
        require(item.get(k) is None, "unexpected inference")
    for k in ("alpha_found", "historical_survivor", "selected"):
        require(item.get(k, False) is False, "positive claim")
    for k in ("prospective_days", "performance_trials_run", "observed_prospective_slots"):
        require(type(item.get(k, 0)) is int and item.get(k, 0) == 0, "nonzero or invalid count")


def report():
    folders = verify()
    batch = intake("merged")
    admission = reconcile(batch)
    by_market = {"US": [], "CN": []}
    for role, folder in folders.items():
        ledger = load(folder/"candidate_ledger.json")
        if isinstance(ledger, list):
            items = ledger
        else:
            require(ledger["alpha_found"] is False, "alpha claim")
            items = ledger["candidates"]
        ids = [v.get("candidate_id", v.get("id")) for v in items]
        require(ids == [v["id"] for v in batch["packets"][role]["attempts"]], "missing trial")
        for name, item in zip(ids, items, strict=True):
            blocked(item)
            by_market["US" if role <= "06" else "CN"].append(
                dict(id=name, status=item["status"], evidence=folder.name+"/candidate_ledger.json",
                     economic_test=False, raw_p=None, verified_days=0))
    independent = load(folders["06"]/"evidence.json")
    cross = independent["batch"]
    all_ids = [x["id"] for rows in by_market.values() for x in rows]
    require(all_ids == cross["ids"] and len(all_ids) == 8 and len(independent["prior_ids"]) == 50
            and not set(map(str.casefold, all_ids)).intersection(map(str.casefold, independent["prior_ids"]))
            and admission["overflow"] == ["02"] and cross["status"] == "HALT"
            and cross["registered"] == admission["total"] == 58
            and cross["denominator"] == admission["denominator"] == 59, "cross-audit mismatch")

    sec = load(folders["01"]/"audit.json")["cohorts"]
    require(all(c["paired"]*5 < 4*c["denominator"] and
                math.isclose(c["paired"]/c["denominator"], c["coverage"]) for c in sec), "coverage")
    ownership = load(folders["02"]/"results.json")
    flags = {k: v["Q3"]["flagged"]["disjoint_issuers"] for k, v in ownership["coverage"].items()}
    require(all(n < 100 for n in flags.values()), "ownership gate")
    plan = load(folders["03"]/"after.json")["planning"]
    require(plan["signal_sessions"] < 40+19*9 == plan["minimum_sessions_for_joint_gates"], "windows")
    cot = load(folders["04"]/"archive_audit.json")
    require(cot["anchored_original_releases"] == 0, "unexpected original")
    cpi = load(folders["05"]/"audit.json")
    diag = revisions(cpi["rows"])
    require(diag["effective_n"] < 48 and cpi["independent_receipts"] == 0
            and diag["changes"] == cpi["changed"]
            and all(cpi[k] == diag[k] for k in ("flips", "comparisons", "flip_months")), "CPI mismatch")
    cn = load(folders["07"]/"evidence.json")
    titles = load(folders["08"]/"results.json")
    case = load(folders["09"]/"result.json")
    require(cn["execution_eligible"] is False and titles["real_import"] == "BLOCKED"
            and case["verified_publication_times"] == case["executable_paths"] == 0, "CN evidence")
    return dict(prior=50, new=8, total=58, denominator=59, budget_halt=["02"],
                markets=by_market, historical_survivors=0, verified_prospective_days=0,
                alpha_found=False, capital=0, status="research_only",
                diagnostics=dict(sec_pairs=[[c["paired"], c["denominator"]] for c in sec],
                                 disjoint_issuers=flags, required_sessions=plan["minimum_sessions_for_joint_gates"],
                                 cot_archive_rows=cot["verified_rows"], cpi=diag,
                                 cn_calendars={v:r["scheduled_sessions"] for v,r in cn["venues"].items()},
                                 synthetic_title_hits=titles["frozen_hits"],
                                 conflicting_dates=case["conflicting_disclosure_dates"],
                                 cn_overlap="possible shared plans, no admissible panel to measure"))


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
