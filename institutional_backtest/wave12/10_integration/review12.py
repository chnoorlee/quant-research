"""Read-only, fail-closed review of public summaries. No data acquisition."""
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import math
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
W10 = ROOT / "wave10/10_integration"
if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
from budget import ALPHA, PRIOR, SLOTS, adjust, probability

LOCK = "0dd4221ffdcd4967ae1e962d01f203c627d34f75766664972bb28b36fed95321"
POLICY10 = "aa9ebb7620afd2877fc9817644df36a7e4570f0c9308d9c070c2e52a537a8403"
CHAIN10 = "7baa623d93e4c34a8fa0a4a3234d998153f3390ba97ddebc2c76f3bbc0e29519"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def pinned(path, expected):
    require(not path.is_symlink() and path.is_file(), "invalid file")
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, "drift " + path.name)
    return data


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate key")
    return dict(pairs)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def instant(value):
    require(isinstance(value, str) and
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z",
                         value), "UTC Z required")
    dt = datetime.fromisoformat(value)
    require(dt.utcoffset() == timezone.utc.utcoffset(None), "UTC required")
    return dt


def baseline():
    rules = json.loads(pinned(HERE / "preregistration.json", LOCK))
    docs = [json.loads(pinned(ROOT / name, expected)) if name.endswith(".json")
            else pinned(ROOT / name, expected) for name, expected in rules["pins"].items()]
    _, old, nine, ten, eleven = docs
    prior_ids = [row["id"] for rows in nine["markets"].values() for row in rows
                 if row["trial"]]
    prior_ids += [r["id"] for e in ten["entries"] for r in e["record"]["candidates"]]
    require(sum(b["candidate_trials"] for b in old["batches"]) == 42
            and len(set(prior_ids)) == 8 and nine["global_registered_trials"] == 49
            and ten["total"] == eleven["prior"] == rules["prior"] == PRIOR
            and eleven["new"] == eleven["historical_survivors"] == 0
            and not eleven["alpha_found"] and eleven["verified_prospective_days"] == 0
            and len(rules["slots"]) == SLOTS, "prior mismatch")
    return rules, set(prior_ids)


POLICY = json.loads(pinned(W10 / "preregistration.json", POLICY10))
pinned(W10 / "forward.py", CHAIN10)
check_chain = runpy.run_path(str(W10 / "forward.py"))["check"]
BOUNDS = dict(pbo=(0, .5), oos_loss_probability=(0, .5), net_sharpe=(.5, math.inf),
              stress25_sharpe=(0, math.inf), drawdown_pct=(0, 25))
EXEC = dict(daily_corr=(.98, 1), equity_gap_pct=(0, 3), rejects=(0, 0))
PAPER = dict(days=(252, math.inf), forward_return=(0, math.inf),
             forward_sharpe=(.5, math.inf), forward_stress25=(0, math.inf),
             forward_drawdown_pct=(0, 25))


def within(facts, bounds):
    for field, (low, high) in bounds.items():
        x = facts.get(field)
        if (type(x) not in (int, float) or not low <= x <= high
                or not math.isfinite(x) or field in ("days", "rejects") and type(x) != int):
            return False
    return True


def passed(facts, *stages):
    fields = POLICY["ordered_gates"]
    return all(facts.get(k) is True for s in stages for k in fields[s]
               if k not in ("bh_within", "bonferroni_global"))


def valid_chain(row, market, receipt, as_of):
    bundle = row.get("paper")
    if not bundle:
        return False
    custody = receipt.get("custody")
    if not check_chain(bundle, market, row["facts"].get("days"), custody):
        return False
    if not receipt.get("history_approved_at"):
        return False
    approved = instant(receipt["history_approved_at"])
    return (bundle["freeze"] == row["rule_sha256"]
            and instant(row["result_at"]) < approved <= as_of
            and approved.date() < date.fromisoformat(bundle["frozen_after"])
            < date.fromisoformat(bundle["as_of"]) <= as_of.date()
            and all(date.fromisoformat(day).isoformat() == day for day in bundle["sessions"]))


def evaluate(batch, receipts, now):
    """Separate reviewer-controlled receipts keyed by role. Never trust worker receipts."""
    rules, old_ids = baseline()
    start = datetime.fromisoformat(rules["recorded_utc"])
    as_of = instant(batch["as_of"])
    require(start <= as_of <= now, "invalid cutoff")
    roles = rules["slots"]
    packets = batch["packets"]
    require(type(packets) is dict and packets.keys() <= roles.keys(), "unknown role")
    pending = []
    overflow = []
    trials = []
    diagnostics = []
    inventory = digest([LOCK, batch])
    for role, market in roles.items():
        packet = packets.get(role)
        receipt = receipts.get(role, {})
        if packet is None:
            pending.append(role)
            continue
        require(set(packet) == {"attempts", "exclusions"} and
                all(type(v) is list for v in packet.values()), "packet schema")
        sealed = (receipt.get("sha256") == digest([inventory, role])
                  and receipt.get("independent_reconciliation") is True)
        if not sealed:
            pending.append(role)
        attempts = list(packet["attempts"])
        for item in packet["exclusions"]:
            replay = item["kind"] == "replay" and item.get("parent") in old_ids
            diagnostic = item["kind"] == "diagnostic" and item.get("outcomes_used") is False
            if sealed and (replay or diagnostic):
                diagnostics.append([role, item["id"], item["kind"]])
            else:
                attempts.append(dict(id=item["id"], status="unverified_exclusion"))
        if len(attempts) > rules["max_new_per_role"]:
            overflow.append(role)
        for row in attempts:
            name = row["id"]
            require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", name),
                    "invalid id")
            repeat = name.casefold() in {i.casefold() for i in old_ids}
            status = row["status"]
            require(status in ("registered", "blocked", "rejected", "insufficient",
                               "exploratory", "unverified_exclusion", "independent"), "status")
            p = row.get("p")
            if p is not None:
                probability(p)
            facts = row.get("facts", {})
            ready = sealed and not repeat and status == "independent"
            if ready:
                ready = (start <= instant(row["registered"]) < instant(row["first_access"])
                         <= instant(row["result_at"]) <= as_of
                         and row.get("sample") == "unseen_history"
                         and bool(re.fullmatch("[a-f0-9]{64}", row.get("rule_sha256", "")))
                         and bool(re.fullmatch("[a-f0-9]{64}", row.get("evidence_sha256", "")))
                         and passed(facts, "DATA", "DESIGN"))
            trials.append((role, market, row, p if ready else None, ready))
    # Resolve identity across the whole batch before any p-value enters BH.
    # Keep all attempts, even if another role renamed a rejected rule.
    names = Counter(row["id"].casefold() for _, _, row, _, _ in trials)
    hashes = Counter(row["rule_sha256"] for _, _, row, _, _ in trials if row.get("rule_sha256"))
    conflicts = [row["id"] for _, _, row, _, _ in trials
                 if names[row["id"].casefold()] > 1 or hashes[row.get("rule_sha256")] > 1]
    trials = [(role, market, row, None, False) if row["id"] in conflicts
              else (role, market, row, p, ready) for role, market, row, p, ready in trials]
    complete = not pending and not overflow and not conflicts
    markets = {"US": [], "CN": []}
    corrections = adjust([t[3] for t in trials])
    for (role, market, row, p, ready), (bh, bonf) in zip(trials, corrections, strict=True):
        facts = row.get("facts", {})
        history = (ready and p is not None and max(bh, bonf) < ALPHA
                   and passed(facts, "INFERENCE") and within(facts, BOUNDS))
        execution = (history and passed(facts, "EXECUTION", "RISK") and within(facts, EXEC)
                     and (market == "US" or all(facts.get(k) is True for k in POLICY["CN"])))
        paper = (complete and execution and passed(facts, "FORWARD") and within(facts, PAPER)
                 and valid_chain(row, market, receipts[role], as_of))
        state = ("closed" if row["status"] == "rejected" else "budget_halt" if overflow
                 else "identity_halt" if conflicts else "pending_reconciliation" if pending else "evidence_required" if not ready
                 else "inference_incomplete" if p is None else "historical_veto_or_gap" if not history
                 else "execution_review" if not execution else "paper_review" if not paper
                 else "manual_review_only")
        markets[market].append(dict(role=role, id=row["id"], status=row["status"],
                                    state=state, observed_p=row.get("p"), eligible_p=p,
                                    bh=float(bh), bonferroni=float(bonf),
                                    historical_screen=bool(history and complete),
                                    execution_screen=bool(execution and complete),
                                    paper_screen=bool(paper)))
    return dict(as_of=batch["as_of"], prior=PRIOR, new=len(trials), total=PRIOR+len(trials),
                denominator=PRIOR+max(len(trials), SLOTS), pending=pending, overflow=overflow,
                conflicts=conflicts, exclusions=diagnostics, markets=markets, status="research_only",
                alpha_found=False, capital=0)


if __name__ == "__main__":
    from intake import intake
    registry = json.loads((HERE / "registry.json").read_bytes(), object_pairs_hook=unique)
    require(registry == intake(), "use the original inventory")
    print(json.dumps(evaluate(registry, {}, datetime.now(timezone.utc)), indent=2))
