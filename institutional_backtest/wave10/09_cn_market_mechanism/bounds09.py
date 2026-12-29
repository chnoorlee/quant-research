"""Evidence-only checks for the three frozen windows. No orders or returns."""
import json
import re
from pathlib import Path
from datetime import datetime, timedelta, time
from fetch09 import WINDOWS


def stamp(value, day, start, end):
    t = datetime.fromisoformat(value)
    return (t.date().isoformat() == day and t.utcoffset() == timedelta(hours=8)
            and start <= t.time() <= end)


def bounds(code, side, evidence):
    """Conditional on a 100-share order and unchanged historical clearing."""
    unknown = [0, 100]
    if code not in WINDOWS or side not in ("buy", "sell"):
        return unknown, "scope"
    signal, first, second = WINDOWS[code]
    day = first if side == "buy" else second
    if not evidence:
        return unknown, "no_verified_chain"
    try:
        e = evidence
        if (e["code"] != code or e["day"] != day or e["source"] != "opening_auction"
                or e["board"] != "SSE_MAIN_A" or e["actions"] != "none"
                or not all(re.fullmatch("[0-9a-f]{64}", e[k]) for k in
                           ("signal_hash","calendar_hash","status_hash","auction_hash"))):
            return unknown, "lineage"
        if not (stamp(e["signal_at"], signal, time(15), time(18))
                and stamp(e["status_at"], day, time.min, time(9,15))
                and stamp(e["match_at"], day, time(9,25), time(9,25))):
            return unknown, "timing"
        if side == "sell" and (e["bought"] != first or type(e["held"]) is not int or e["held"] != 100):
            return unknown, "inventory"
        if e["state"] == "halt" and e.get("price") is None and e.get("shares") is None:
            return [0,0], "halt"
        if e["state"] != "ordinary":
            return unknown, "state"
        lo, hi, px, n = [e[k] for k in ("lower","upper","price","shares")]
        if not all(type(x) is int and x > 0 for x in (lo,hi,px,n)) or hi-lo < 2 or not lo <= px <= hi:
            return unknown, "units"
        edge = hi-1-px if side=="buy" else px-lo-1
        if edge < 0:
            return [0,0], "outside_limit"
        if edge == 0:
            return unknown, "queue"
        return unknown, "thin" if n < 100000 else "proxy_only"
    except (KeyError, TypeError, ValueError):
        return unknown, "invalid"


def verify(audit):
    records = {r["key"]:r for r in audit["records"]}
    if len(records) != 9 or len(audit["records"]) != 9:
        raise ValueError("source count")
    for code, dates in WINDOWS.items():
        for src in ("sohu","qq2"):
            base, other = records["qq"+code], records[src+code]
            if audit["checks"][code][src] == ["agree"]*3:
                if (base["dates"] != dates or other["dates"] != dates or
                        not re.fullmatch("[0-9a-f]{64}", base["normalized_sha256"]) or
                        base["normalized_sha256"] != other["normalized_sha256"]):
                    raise ValueError("normalized evidence mismatch")


def report():
    def load(name):
        return json.loads(Path(__file__).with_name(name+".json").read_text())["checks"]
    initial, second, final = map(load, ("evidence","comparison","stability"))
    audit = json.loads(Path(__file__).with_name("stability.json").read_text())
    verify(audit)
    rejected = []
    for code, dates in WINDOWS.items():
        if dates != initial[code]["expected"]:
            raise ValueError("window mismatch")
        rejected.append(dict(code=code, dates=dates, daily=len(initial[code]["daily_union"]),
                             sina_matches=list(second[code].values()).count("agree"),
                             stable=final[code]["qq2"].count("agree"),
                             sohu_matches=final[code]["sohu"].count("agree"),
                             entry=bounds(code,"buy",None), exit_if_held=bounds(code,"sell",None),
                             missing=["PIT","official_limits","auction","actions","terminal_path"]))
    return dict(rejected=rejected, verified_fills=None, returns=None, status="data_blocked")


if __name__ == "__main__":
    print(json.dumps(report(),indent=2))
