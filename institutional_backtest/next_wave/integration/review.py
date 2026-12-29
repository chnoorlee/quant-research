"""Offline Wave 9 research inventory. Never imports worker code or issues orders."""
from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
from shutil import copyfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from institutional_backtest.research_ledger import build_research_ledger

BASE = "c0f4f874a6443715eaa73fc306055de2ecb7ebba"
PINS = {
    "results/research_ledger.json": "4830d75538987d93faf30263bd66414c6678d4b099e5bda901678dfa6c9d7d84",
    "results/research_ledger.md": "469252b51fd93e851a8dbe0346e9279c167984753798ca5f51eb79161308f4ac",
    "alpha_acceptance_contract.yaml": "8471d10228fe84fb38d566af232ff58f09bb59a2931f8829bf0c2ce950443a75",
    "next_wave/integration/registry.json": "982ebf9a69fbc10eb63ffdaaa90cb10ceaa30af6322414bf7cdb85662eacc09d",
}
REQUIRED = {"README.md", "WORKER_DONE.md", "preregistration.json", "manifest.json",
            "candidate_ledger.json"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def strict_json(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(pairs) == len(result), "duplicate JSON keys")
        return result

    def inspect(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key.casefold() in {"alpha_found", "live_ready", "automatic_live_trading"}:
                    require(child is False, "forbidden promotion")
                inspect(child)
        elif isinstance(value, list):
            for child in value:
                inspect(child)
        elif isinstance(value, float):
            require(math.isfinite(value), "nonfinite evidence")

    obj = json.loads(raw, object_pairs_hook=unique)
    inspect(obj)
    return obj


def baseline(root=ROOT):
    for name, expected in PINS.items():
        require(digest(root / name) == expected, f"changed pin: {name}")
    old = strict_json((root / "results/research_ledger.json").read_bytes())
    # The legacy builder also writes both ledger files. Isolate all its I/O.
    with TemporaryDirectory() as scratch:
        staging = Path(scratch)
        contract = old["acceptance_contract"]["path"]
        copyfile(root / contract, staging / contract)
        for batch in old["batches"]:
            config = batch["config"]
            copyfile(root / config, staging / config)
            report = batch["report"]
            relative = Path("results") / report.replace("_report.json", "_research") / report
            (staging / relative).parent.mkdir(parents=True, exist_ok=True)
            copyfile(root / relative, staging / relative)
        require(old == build_research_ledger(staging), "historical evidence mismatch")
    require(sum(b["candidate_trials"] for b in old["batches"]) == 42, "trial count")
    return old["global_nonbaseline_trial_count"]


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "timezone missing")
    return stamp


def audit_timing(events, market):
    """Check normalized evidence against the supplied local exchange schedule."""
    from zoneinfo import ZoneInfo
    zone = ZoneInfo({"US": "America/New_York", "CN": "Asia/Shanghai"}[market])
    require(isinstance(events, list) and events, "missing events")
    for row in events:
        public, known, close, next_open, fill = [
            timestamp(row[k]).astimezone(zone) for k in
            ("published", "available", "signal_close", "next_open", "fill")
        ]
        require(public <= known <= close < next_open <= fill, "look-ahead")
        require(close.date() < next_open.date(), "same session")
        if market == "CN":
            require(row["long_only"] is True and row["tradable"] is True, "CN fill")
            require(timestamp(row["exit"]).astimezone(zone).date() > fill.date(), "CN T+1")


def inventory(folder):
    """Only reviewed UTF-8 source, documentation and aggregate JSON are eligible."""
    require(folder.is_dir() and not folder.is_symlink(), "invalid role directory")
    files = {}
    for path in sorted(folder.rglob("*")):
        require(not path.is_symlink(), "symlink")
        if "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        name = path.relative_to(folder).as_posix()
        require(name == ".gitignore" or re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", name), "unsafe name")
        if path.is_dir():
            continue
        require(path.is_file() and (name == ".gitignore" or path.suffix in {".py", ".md", ".json"}), name)
        require(0 < path.stat().st_size <= 2_000_000, name)
        raw = path.read_text(encoding="utf8")
        require(not re.search(r"(?i)-----BEGIN .*PRIVATE KEY|gh[pousr]_[\w]{24,}|"
                              r"https?://[^/\s]+@|[?&](api_key|token|password)=[^&\s]+|"
                              r"authorization:\s*bearer\s+\S+|/home/agent/|/workspace/scratch/", raw),
                f"review private content: {name}")
        if path.suffix == ".json":
            strict_json(raw)
        files[name] = digest(path)
    require(REQUIRED <= files.keys(), "incomplete package")
    return files


def check_review(folder, reg, review, market):
    files = inventory(folder)
    require(files == review["files"], "unreviewed file or evidence drift")
    require(files["preregistration.json"] == reg["sha256"], "registration changed")
    require(timestamp(review["completed"]) >= timestamp(reg["registered"]), "result before freeze")
    require(review["selection"] in ("none", "development_only"), "holdout selection")
    require(review["sample"] == "historical_exploratory", "holdout relabelled")
    require(review["tests_passed"] is True, "unverified tests")
    for field in ("sources", "costs", "limitations", "test_command", "outcome"):
        require(isinstance(review[field], str) and review[field].strip(), field)
    ledger = strict_json((folder / "candidate_ledger.json").read_bytes())
    manifest = strict_json((folder / "manifest.json").read_bytes())
    require(BASE in json.dumps(manifest), "wrong base")
    rows = ledger if isinstance(ledger, list) else ledger.get("candidates", [])
    require(isinstance(rows, list) and len(rows) == int(reg["trial"]), "trial mismatch")
    if reg["trial"]:
        require(rows[0].get("candidate_id", rows[0].get("id")) == reg["id"], "wrong trial")
    if isinstance(ledger, dict):
        for field in ("nonbaseline_count", "nonbaseline_trials", "nonbaseline_attempts"):
            if field in ledger:
                require(ledger[field] == int(reg["trial"]), "count mismatch")
    status = review["status"]
    require(status in ({"blocked", "rejected", "insufficient", "exploratory"} if reg["trial"]
                       else {"diagnostic"}), "invalid verdict")
    evidence = review["evidence"]
    require(evidence in files and evidence.endswith(".json"), "missing evidence")
    if "events" in review:
        audit_timing(review["events"], market)
    return {k: review[k] for k in ("status", "outcome", "sources", "costs", "limitations",
                                    "evidence", "test_command", "sample", "selection")}


def validate_evidence(root, role, reg, review):
    folder = root / "next_wave" / role
    number = int(role[:2])

    def read(name):
        return strict_json((folder / name).read_bytes())

    manifest = read("manifest.json")
    require(reg["commit"] in manifest.values(), "registration reference")
    require(reg["commit"] in (folder / "WORKER_DONE.md").read_text(), "receipt")
    files = review["files"]
    for key in ("generated_sha256", "generated", "sha256"):
        declared = manifest.get(key)
        if isinstance(declared, dict):
            for name, expected in declared.items():
                if number == 1 and name == ".scores.json":
                    continue  # Local-only panel verified separately during integration.
                require(files.get(name) == expected, f"manifest mismatch: {role}/{name}")

    def cache(directory, hashes):
        for name, expected in hashes.items():
            path = (root / directory / name).resolve()
            require(path.is_relative_to(root.resolve()) and digest(path) == expected,
                    f"input mismatch: {name}")

    data = read(review["evidence"])
    ledger = read("candidate_ledger.json")
    row = ledger[0] if number == 1 else (ledger["candidates"] or [{}])[0]
    verdict = {1: "rejected", 2: "insufficient", 3: "rejected", 4: "rejected",
               5: "exploratory", 6: "diagnostic", 7: "diagnostic", 8: "blocked", 9: "blocked"}
    require(review["status"] == verdict[number], "review verdict drift")
    if number == 1:
        cache(folder, manifest["sources"]["cache_sha256"])
        require(len(data["coverage"]) == 13 and all(
            r["close"] < r["entry"] < r["exit"] for r in data["coverage"]), "annual timing")
        for split, values in row["splits"].items():
            for key, val in values.items():
                require(data["splits"][split][key] == val, "annual values")
    elif number == 2:
        cache("data_cache", {k: v for k, v in manifest["input_sha256"].items()
                             if not k.endswith(".zip")})
        require(data["decision"] == row["decision"] == "INSUFFICIENT", "sample size")
    elif number == 3:
        for directory in ("data_cache", "sector_data_cache"):
            cache(directory, {k: v for k, v in manifest["sources"][directory].items()
                              if k.endswith(".parquet")})
        require(timestamp(reg["registered"]) <= timestamp(data["start"]) <=
                timestamp(data["end"]) <= timestamp(review["completed"]), "event timing")
        require(all(row[k] == v for k, v in data["result"].items()), "event result")
        return row["hac"]["p"]
    elif number == 4:
        cache("sector_data_cache", manifest["sources"][1]["sha256"])
        audit = read("audit.json")
        require(len(audit) == 84 and all(item["signal"] < item["entry"].replace("-", "")
                                         for item in audit), "FINRA timing")
        for split in ("development", "veto"):
            require(data[split]["failed_checks"] == row["checks"][split], "FINRA veto")
    elif number == 5:
        cache("sector_data_cache", {k: v["sha256"] for k, v in manifest["prices"]["files"].items()})
        require(len(data["events"]) == row["events"] and all(
            e["release"] < e["close"] < e["entry"] < e["exit"] for e in data["events"]),
            "release timing")
        require(row["p_one_sided"] == data["one_sided_p"], "permutation result")
        return data["one_sided_p"]
    elif number == 6:
        cache(".", manifest["inputs"])
        require(data["capital"] == 0 and data["orders"] == [], "capital")
    elif number == 7:
        require(not data["pit"] and ledger["diagnostics"][0]["performance"] is None,
                "unverified execution")
    elif number == 8:
        require(data["executable_events"] == 0 and data["performance"] is None
                and row["performance"] is None, "unverified disclosure")
    elif number == 9:
        require(data["historical_performance"] is None and data["real_complete_panels"] == 0
                and row["returns"] is None, "unverified auction")


def summarize(root=ROOT, complete=False):
    prior = baseline(root)
    wave = root / "next_wave"
    registry = strict_json((wave / "integration/registry.json").read_bytes())
    reviews = strict_json((wave / "integration/reviews.json").read_bytes())
    require(reviews.keys() <= registry.keys(), "unknown review")
    require({p.name for p in wave.iterdir() if p.name[:1].isdigit()} == reviews.keys(),
            "unreviewed or missing package")
    markets = {"US": [], "CN": []}
    trials = sum(r["trial"] for r in registry.values())
    seen = set()
    if "06_us_pit_quality" in reviews:
        prior_ids = strict_json((wave / "06_us_pit_quality/evidence.json").read_bytes())
        seen = {name.casefold() for group in prior_ids["history"]["ids"].values()
                for name in group}
        require(len(seen) == prior, "duplicate historical ID")
    for role, reg in registry.items():
        market = role[3:5].upper()
        key = reg["id"].casefold()
        require(key not in seen, "duplicate ID")
        seen.add(key)
        row = dict(role=role, **reg, status="pending")
        if role in reviews:
            row.update(check_review(wave / role, reg, reviews[role], market))
            p = validate_evidence(root, role, reg, reviews[role])
            if p is not None:
                require(0 <= p <= 1, "invalid p")
                row.update(raw_p=p, within_single_trial_bh=p,
                           global_bonferroni=min(1.0, p * (prior + trials)))
        markets[market].append(row)
    pending = sorted(registry.keys() - reviews.keys())
    require(not complete or not pending, "incomplete wave")
    return dict(schema_version=1, base=BASE, historical_trials=prior, registered_trials=trials,
                global_registered_trials=prior + trials, pending=pending, markets=markets,
                verified_new_prospective_days=0, alpha_found=False, status="research_only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete", action="store_true", help="fail on pending roles")
    parser.add_argument("--market", choices=["US", "CN"])
    args = parser.parse_args()
    report = summarize(complete=args.complete)
    if args.market:
        report["markets"] = {args.market: report["markets"][args.market]}
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
