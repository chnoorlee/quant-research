"""Offline metadata preflight. Does not read or approve return series."""
from datetime import datetime, timezone
from itertools import combinations
import json
from pathlib import Path
import re
import unicodedata

HERE = Path(__file__).resolve().parent
FLAG = ("official_download","academic_scope","environment_scope",
        "upstream_clear","method_verified","sample_verified")
TEXT = ("producer","implementation","vintage","input_family")
MONTHS = [f"{y}-{m:02}" for y in range(2020,2026) for m in range(1,13)]


def digest(s):
    return isinstance(s,str) and bool(re.fullmatch("[0-9a-f]{64}",s))


def canonical(s):
    return " ".join(unicodedata.normalize("NFKC",s).casefold().split())


def reasons(row):
    why = []
    if row.get("definition") != "CH3_VMG":
        why.append("definition")
    if row.get("block"):
        why.append("review_veto")
    why.extend(k for k in FLAG if row.get(k) is not True)
    why.extend(k for k in TEXT if not isinstance(row.get(k),str) or not row[k].strip())
    why.extend(k for k in ("method_hash","license_hash","release_manifest_hash")
               if not digest(row.get(k)))
    if "series_hash" in row and not digest(row["series_hash"]):
        why.append("series_hash")
    if row.get("months") != MONTHS:
        why.append("paired_window")
    return why


def pairs(rows):
    if len(set(canonical(x["id"]) for x in rows)) != len(rows):
        raise ValueError("duplicate source")
    clean = [x for x in rows if not reasons(x)]
    return [[a["id"],b["id"]] for a,b in combinations(clean,2)
            if all(canonical(a[k]) != canonical(b[k]) for k in
                   ("producer","implementation","input_family","release_manifest_hash"))
            and ("series_hash" not in a or "series_hash" not in b
                 or a["series_hash"] != b["series_hash"])]


def stamp(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError("timezone required")
    return t.astimezone(timezone.utc)


def forward_check(receipts, freeze):
    """Check first-seen prospective metadata. An internal hash never proves time."""
    seen = set()
    observed = set()
    last = stamp(freeze)
    expected = last.year*12 + last.month + 1
    for x in receipts:
        t = stamp(x["observed_utc"])
        if t <= last or not digest(x["sha256"]):
            raise ValueError("time sequence or digest")
        if x["sha256"] in observed:
            raise ValueError("duplicate payload")
        observed.add(x["sha256"])
        month = datetime.strptime(x["month"],"%Y-%m").date()
        if month in seen or month.strftime("%Y-%m") != x["month"]:
            raise ValueError("revision requires separate quarantine")
        if not stamp(freeze).date() < month < t.date().replace(day=1):
            raise ValueError("require a full new completed month")
        if month.year*12 + month.month != expected:
            raise ValueError("missing or unordered observation month")
        expected += 1
        seen.add(month)
        last = t
    return {"local_observations":len(seen),"external_witness_verified":False,
            "prospective_sessions_credited":0}


def report():
    rows = json.loads((HERE/"registry.json").read_bytes())
    notices = json.loads((HERE/"observations.json").read_bytes())
    return dict(rejections={x["id"]:reasons(x) for x in rows},
                metadata_pairs_for_review=pairs(rows),
                full_page_marker_checks=sum(x.get("all_markers") is True for x in notices.values()),
                page_attempts=len(notices), performance=None, alpha_found=False,
                prospective_sessions_credited=0)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
