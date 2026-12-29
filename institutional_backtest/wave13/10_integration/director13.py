"""Strict public-summary arithmetic. No access to underlying return observations."""
from fractions import Fraction
from math import erfc, sqrt, isfinite, isclose
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe13 import HOME, LOCK, pin, check


def baseline():
    policy = pin(HOME/"preregistration.json", LOCK)
    root = HOME.parents[1]
    from hashlib import sha256
    check(sha256((root/"alpha_acceptance_contract.yaml").read_bytes()).hexdigest()
          == policy["contract_sha256"], "contract drift")
    old = pin(root/"wave12/10_integration/global_ledger.json", policy["ledger_sha256"])
    check(old["total"] == policy["prior"] == 58 and old["denominator"] == policy["prior_floor"] == 59
          and old["verified_prospective_days"] == old["historical_survivors"] == 0
          and old["alpha_found"] is False, "historical drift")
    return old


def family(values, stricter=5):
    baseline()
    check(type(stricter) is int and stricter >= 5, "invalid reserve")
    size = max(len(values), stricter)
    pairs = []
    for index, value in enumerate(values):
        if value is None:
            value = 1
        check(type(value) in (float, int) and 0 <= value <= 1, "bad p")
        pairs.append((Fraction(str(value)), index))
    q = Fraction(1)
    tests = [None] * len(pairs)
    for rank, (p, index) in reversed(list(enumerate(sorted(pairs), 1))):
        q = min(q, p*size/rank)
        tests[index] = dict(raw=values[index], bh=float(q), bonferroni=float(min(1, p*(59+size))))
    return dict(total_counted=58+len(values), supervisor_floor=59+max(5,len(values)),
                batch=size, denominator=59+size, overflow=len(values)>5, tests=tests)


def classify(observed, kind, executable=False):
    check(kind in {"aggregate", "single_stock", "metadata", "synthetic"}, "unknown tier")
    check(type(observed) is bool and type(executable) is bool, "invalid observation")
    if kind == "synthetic":
        return "test_only"
    if kind == "metadata" or not observed:
        return "feasibility"
    if kind == "aggregate":
        return "aggregate_history"
    return "security_review_required" if executable else "execution_blocked"


def close(a, b):
    check(type(a) in (int, float) and type(b) in (int, float) and isfinite(a) and isfinite(b)
          and isclose(a, b, rel_tol=1e-9, abs_tol=1e-11), "inconsistent arithmetic")


def contrast(block, n, denominator):
    check(type(block["n"]) is int and block["n"] == n, "warmup or overlap drift")
    costs = block["costs"]
    check(set(costs) == {"0","10","25","50"}, "missing costs")
    for label in ("candidate", "equal"):
        base = costs["0"][label]
        for tier, stats in costs.items():
            row = stats[label]
            close(row["annual_L1"], base["annual_L1"])
            check(base["annual_L1"] >= 0 and row["vol_ann"] > 0 and
                  0 <= row["max_drawdown"] <= 1, "invalid metric")
            close(row["mean_ann"], base["mean_ann"]-base["annual_L1"]*int(tier)/10000)
            close(row["sharpe"], row["mean_ann"]/row["vol_ann"])
    close(costs["0"]["equal"]["annual_L1"], 24/n)
    a, b = costs["10"]["candidate"], costs["10"]["equal"]
    p = erfc(block["hac"]["t"]/sqrt(2))/2
    close(block["hac"]["one_sided_p"], p)
    delta = a["sharpe"]-b["sharpe"]
    gates = {"sharpe":a["sharpe"]>=.5, "improvement":delta>=.10,
             "risk":a["vol_ann"]/b["vol_ann"]<=.95, "mean":a["mean_ann"]>b["mean_ann"],
             "drawdown":a["max_drawdown"]<=.25, "stress":costs["25"]["candidate"]["sharpe"]>=0,
             "alpha":p<.05/denominator}
    vetoes = [k for k, passed in gates.items() if not passed]
    check(vetoes == block["vetoes"], "veto drift")
    return dict(n=n, delta_sharpe=delta, volatility_ratio=a["vol_ann"]/b["vol_ann"],
                delta_mean_bp=(a["mean_ann"]-b["mean_ann"])*10000, p=p, vetoes=vetoes)


def aggregate(data, budget):
    check(budget["reserved_wave13"] == budget["BH_pad_to"] == 9 and
          budget["global_denominator_floor"] == 68, "weaker peer budget")
    main = data["primary"]
    windows = dict(development=30*12-37, validation=15*12-37, historical_veto=16*12-37)
    check(set(main["segments"]) == set(windows), "missing split")
    splits = {key: contrast(main["segments"][key], n, 68) for key,n in windows.items()}
    p = max(x["p"] for x in splits.values())
    close(main["raw_p"], p)
    close(main["bonferroni"], min(1,68*p))
    close(main["bh_padded"], min(1,9*p))
    v = data["version_audit"]
    close(v["difference"], abs(v["new_delta"]-v["old_delta"]))
    stable = v["difference"] < .05 and v["old_pass"] == v["new_pass"]
    check(stable is v["stable"], "vintage decision drift")
    check(bool(splits["development"]["vetoes"]) and main["passed"] is False
          and data["status"] == "rejected" and data["alpha_found"] is False
          and data["prospective_days"] == 0, "unexpected conclusion")
    return dict(scope=classify(True,"aggregate"), decision="rejected", splits=splits,
                p=p, version_stability=stable, independent_stock_replay=False,
                alpha_found=False, capital=0, verified_days=0)
