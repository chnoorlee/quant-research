"""Offline single-event diagnostic. Inputs are audited snapshots, never orders."""
import json
from datetime import date, datetime, time, timedelta
from math import isfinite
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMPACT = (0, 5, 10, 25, 50)


def integer(value, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError("invalid unit")
    return value


def fee(amount, selling, impact):
    return max(5, amount * .0005) + amount * (.1 + 5 * selling + impact) / 10000


def band(row, field):
    low, high, px = [integer(row[k]) for k in ("lower", "upper", field)]
    if high - low < 2 or not low <= px <= high:
        raise ValueError("invalid official price")
    return low, high, px


def blocked(reason):
    return dict(status="data_blocked", reason=reason)


def replay(signal, calendar, days):
    try:
        return _replay(signal, calendar, days)
    except (KeyError, TypeError, ValueError, OverflowError):
        return blocked("missing_or_invalid_input")


def _replay(s, calendar, days):
    sessions = [date.fromisoformat(x) for x in calendar]
    if sessions != sorted(set(sessions)) or not sessions:
        return blocked("calendar")
    t = date.fromisoformat(s["date"])
    pos = sessions.index(t)
    if t.year != 2024 or s["board"] != "SSE_MAIN_A":
        return dict(status="outside")
    if s["pit"] is not True or s["official_raw"] is not True or not s["id"]:
        return blocked("provenance")
    stamp = datetime.fromisoformat(s["available"])
    if (stamp.utcoffset() != timedelta(hours=8) or stamp.date() != t or
            not time(15) <= stamp.time() <= time(18)):
        return blocked("vintage")
    if s["regime"] in ("special", "halt", "risk", "partial", "unlimited"):
        return dict(status="outside")
    if s["regime"] != "ordinary":
        return blocked("regime")
    if integer(s["age"]) < 60:
        return dict(status="outside")
    _, high, close = band(s, "close")
    if high != close:
        return dict(status="no_event")
    entry = None
    delays = 0
    for session in sessions[pos + 1:]:
        d = days[session.isoformat()]
        if d["id"] != s["id"] or d["verified"] is not True:
            return blocked("auction_provenance")
        if d["action"] != "none":
            return blocked("action_or_delisting")
        buying = entry is None
        if d["state"] in ("halt", "no_auction", "ineligible"):
            if buying:
                return dict(status="missed_entry")
            delays += 1
            continue
        if d["state"] != "regular":
            return blocked("unknown_state")
        low, high, px = band(d, "auction")
        shares = integer(d["shares"])
        crosses = px < high - 1 if buying else px > low + 1
        if not crosses or shares < 100000:
            if buying:
                return dict(status="missed_entry")
            delays += 1
            continue
        index = d["index_open"]
        if type(index) not in (float, int) or not isfinite(index) or index <= 0:
            return blocked("benchmark")
        # 100 shares * fen / 100 = yuan. No intraday recycling.
        if buying:
            entry, benchmark, start = px, index, session
            continue
        net = {str(b): (px - fee(px, True, b)) /
               (entry + fee(entry, False, b)) - 1 for b in IMPACT}
        return dict(status="proxy_only", buy=start.isoformat(), sell=session.isoformat(),
                    delayed=delays, net=net, index_return=index / benchmark - 1,
                    base_excess=net["5"] - (index / benchmark - 1))
    return blocked("open_position" if entry else "no_next_session")


def synthetic():
    s = dict(id="SYNTH", date="2024-01-05", age=60, pit=True, official_raw=True,
             board="SSE_MAIN_A", available="2024-01-05T16:00:00+08:00",
             regime="ordinary", lower=900, upper=1100, close=1100)
    c = [s["date"], "2024-01-08", "2024-01-09", "2024-01-10"]
    row = dict(id="SYNTH", verified=True, state="regular", lower=990, upper=1210,
               auction=1100, shares=100000, index_open=3000, action="none")
    return s, c, {k: row.copy() for k in c[1:]}


def diagnostic():
    s, c, days = synthetic()
    cases = {}
    for label, i, change in [
            ("normal", 1, {}), ("locked_buy", 1, dict(auction=1210)),
            ("halt_buy", 1, dict(state="halt")), ("halt_sell", 2, dict(state="halt")),
            ("locked_sell", 2, dict(auction=990)), ("terminal", 2, dict(action="delist")),
            ("thin", 1, dict(shares=99999)), ("queue", 1, dict(auction=1209))]:
        rows = {**days, c[i]: {**days[c[i]], **change}}
        if label == "locked_sell":
            rows[c[3]] = dict(days[c[3]], lower=891, upper=1089, auction=990)
        r = replay(s, c, rows)
        cases[label] = {k: v for k, v in r.items() if k in ("status", "delayed", "reason")}
    records = json.loads((HERE / "coverage.json").read_text())
    return dict(synthetic_only=cases, direct_pdfs=sum(x.get("pdf", False) for x in records),
                real_complete_panels=0, historical_performance=None,
                status="data_blocked", alpha_found=False)


if __name__ == "__main__":
    print(json.dumps(diagnostic(), indent=2))
