"""Nonfinancial local metadata checks. No API, uploads, downloads or trading."""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

COMMON = {"calendar", "universe", "corporate_actions", "terminal_events", "vintages"}
MARKETS = {
    "US": ("WRDS", "America/New_York", {"stock", "events", "link_history", "original_filing"}),
    "CN": ("CSMAR", "Asia/Shanghai", {"historical_status", "daily_limits", "auction", "allocation", "fees"}),
}
CONSENT = {"individual", "module_scope", "research_use", "processing_site", "private_storage",
           "retention_checked", "no_external_processing"}
HEX = re.compile("[a-f0-9]{64}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def require(ok):
    if not ok:
        raise ValueError("denied")


def decode(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(pairs) == len(obj))
        return obj
    require(type(data) is bytes and 0 < len(data) <= 16384)
    return json.loads(data.decode("utf8"), object_pairs_hook=unique)


def instant(text):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text))
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def inspect_bundle(scope, approval, evidence, pins, now):
    vendor, zone, modules = MARKETS[scope]
    require(type(pins) is dict and set(pins) == {"approval", "evidence", "session"})
    require(type(approval) is bytes and 0 < len(approval) <= 16384)
    require(digest(approval) == pins["approval"])
    a = decode(approval)
    require(set(a) == {"scope", "vendor", "modules", "signoff", "start", "expiry"})
    require(a["scope"] == scope and a["vendor"] == vendor)
    require(a["modules"] == sorted(modules | COMMON))
    require(set(a["signoff"]) == CONSENT and all(v is True for v in a["signoff"].values()))
    require(instant(a["start"]) <= now < instant(a["expiry"]))
    require(type(evidence) is bytes and 0 < len(evidence) <= 16384)
    require(digest(evidence) == pins["evidence"])
    e = decode(evidence)
    require(set(e) == {"scope", "approval", "sources", "close", "next_open", "calendar_verified"})
    require(e["scope"] == scope and e["approval"] == pins["approval"])
    require(e["calendar_verified"] is True and set(e["sources"]) == modules | COMMON)
    close, opening = instant(e["close"]), instant(e["next_open"])
    local = ZoneInfo(zone)
    # Independent schedule is supplied by the local reviewer, not the evidence author.
    require(pins["session"] == [scope, e["close"], e["next_open"]])
    c, o = close.astimezone(local), opening.astimezone(local)
    require(c.weekday() < 5 and o.weekday() < 5 and c.date() < o.date() and close <= now)
    require(c.strftime("%H:%M:%S") in ({"13:00:00", "16:00:00"} if scope == "US" else {"15:00:00"}))
    require(o.strftime("%H:%M:%S") == "09:30:00")
    for item in e["sources"].values():
        require(set(item) == {"hash", "published", "received", "reviewed"})
        require(item["reviewed"] is True and HEX.fullmatch(item["hash"]))
        require(instant(item["published"]) <= instant(item["received"]) <= close)


def local_preflight(scope, approval, evidence, pins):
    """Return only a local structural decision, never module rights or data."""
    try:
        inspect_bundle(scope, approval, evidence, pins, datetime.now(timezone.utc))
    except Exception:
        return "BLOCKED"
    return "LOCAL_METADATA_ONLY"


def synthetic(scope):
    vendor, _, modules = MARKETS[scope]
    fields = sorted(modules | COMMON)
    approval = pack(dict(scope=scope, vendor=vendor, modules=fields,
                         signoff=dict.fromkeys(sorted(CONSENT), True),
                         start="2024-01-01T00:00:00Z", expiry="2024-02-01T00:00:00Z"))
    hour, opening = ("21:00", "14:30") if scope == "US" else ("07:00", "01:30")
    sources = {k: dict(hash=digest(("synthetic/" + k).encode()), reviewed=True,
                       published="2024-01-02T01:00:00Z", received="2024-01-02T02:00:00Z")
               for k in fields}
    evidence = pack(dict(scope=scope, approval=digest(approval), sources=sources,
                         close=f"2024-01-02T{hour}:00Z", next_open=f"2024-01-03T{opening}:00Z",
                         calendar_verified=True))
    return approval, evidence, dict(approval=digest(approval), evidence=digest(evidence),
                                    session=[scope, f"2024-01-02T{hour}:00Z",
                                             f"2024-01-03T{opening}:00Z"])


def baseline():
    root = Path(__file__).resolve().parents[2]
    require(digest((root / "alpha_acceptance_contract.yaml").read_bytes()) ==
            "8471d10228fe84fb38d566af232ff58f09bb59a2931f8829bf0c2ce950443a75")
    require(digest((root / "wave10/10_integration/global_ledger.json").read_bytes()) ==
            "16ede5983a01182f637f45c81cdafac614b4b4552a3ad856d9c7073df0d7e020")


def main(args):
    if args != ["--synthetic"]:
        print("BLOCKED")
        return 2
    try:
        baseline()
        for scope in MARKETS:
            inspect_bundle(scope, *synthetic(scope), instant("2024-01-05T00:00:00Z"))
    except Exception:
        print("BLOCKED")
        return 2
    print('{"synthetic":"PASS","entitlement":"UNKNOWN","real_import":"BLOCKED",'
          '"verified_days":0,"alpha_found":false,"capital":0}')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
