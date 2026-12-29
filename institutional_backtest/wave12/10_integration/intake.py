"""Reconstruct the pre-result intake from nine public preregistrations only."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review12 import HERE, ROOT, evaluate, instant, pinned, require, unique

INVENTORY = "f2fd8ee1e8d3215ce81d39f7192b09438871d35074fdf20de5d063abe14e4976"


def registration_ids(role, doc):
    if role == "02":
        require(doc["nonbaseline_trials"] == len(doc["candidates"]) == 2, "conditional trial")
        return [item["id"] for item in doc["candidates"]]
    if role == "06":
        require(doc["nonbaseline_trials"] == 0 and not doc["candidate_ids"], "diagnostic")
        return []
    if role == "07":
        require("zero alpha trials" in doc["scope"], "infrastructure")
        return []
    return [doc.get("candidate_id", doc.get("id"))]


def intake(location=None):
    src = json.loads(pinned(HERE / "sources.json", INVENTORY), object_pairs_hook=unique)
    batch = dict(as_of=src["as_of"], packets={})
    for role, meta in src["roles"].items():
        require(datetime.fromisoformat(meta["committed"]) <= instant(src["as_of"]), "late source")
        if location:
            path = ROOT / "wave12" / meta["role"]
            if location == "siblings":
                path = HERE.parents[3] / meta["role"] / "institutional_backtest/wave12" / meta["role"]
            doc = json.loads(pinned(path / "preregistration.json", meta["sha256"]),
                             object_pairs_hook=unique)
            require(registration_ids(role, doc) == meta["ids"], "unreconciled identity")
        # Only a registration count. A digest of a proposal is not a rule or data receipt.
        rows = [dict(id=name, status="registered", proposal_sha256=meta["sha256"])
                for name in meta["ids"]]
        batch["packets"][role] = dict(attempts=rows, exclusions=[])
    return batch


def reconcile(current):
    """Do not let an updated ledger delete, move or silently change a frozen proposal."""
    for role, packet in intake()["packets"].items():
        rows = current["packets"][role]["attempts"]
        for old in packet["attempts"]:
            require(any(r["id"] == old["id"] and r.get("proposal_sha256") == old["proposal_sha256"]
                        for r in rows), "missing registration " + old["id"])
    return evaluate(current, {}, datetime.now(timezone.utc))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", choices=["siblings", "merged"])
    parser.add_argument("--registry", action="store_true")
    args = parser.parse_args()
    data = intake(args.verify)
    if not args.registry:
        require(json.loads((HERE / "registry.json").read_bytes(), object_pairs_hook=unique) == data,
                "intake drift")
    print(json.dumps(data if args.registry else reconcile(data), indent=2))
