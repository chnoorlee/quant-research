"""Public notice cross-checks only. Dates are Shanghai local. No vendor path."""
import json
from grid12 import reconcile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from hashlib import sha256

HERE = Path(__file__).resolve().parent
VENUES = {"XSHG","XSHE","XBSE"}
GAPS = ("reuse_scope", "historical_security_grid", "raw_open",
        "daily_bands_and_halts", "rights_and_exit_cash", "settled_inventory",
        "complete_fees_and_impact", "auction_allocation", "independent_replay")


def read(name):
    return json.loads((HERE/name).read_bytes())


# Manually reviewed against the three exchange notices. Re-review any change.
REVIEWED_2025 = [[1,1,1,1],[1,28,2,4],[4,4,4,6],[5,1,5,5],[5,31,6,2],[10,1,10,8]]


def schedule(doc, url):
    if doc.get("http") != 200 or doc["url"] != url or "error" in doc:
        raise ValueError("unverified holiday notice")
    blocks = doc["closures"]
    if blocks != REVIEWED_2025:
        raise ValueError("holiday parse incomplete")
    closed = set()
    last = date(2024,12,31)
    for m,d,m2,d2 in blocks:
        a,b = date(2025,m,d), date(2025,m2,d2)
        if not last < a <= b:
            raise ValueError("overlapping or reversed calendar")
        closed.update(a+timedelta(days=i) for i in range((b-a).days+1))
        last = b
    year = (date(2025,1,1)+timedelta(days=i) for i in range(365))
    return tuple(d.isoformat() for d in year if d.weekday()<5 and d not in closed)


def next_session(days, d):
    """Use known calendar only. Do not invent the next year."""
    return next((t for t in days if t>d),None)


def alias(code, session, transition):
    """Retrospective identity check only. Not a PIT membership signal."""
    expected = transition["old"] if session < transition["day"] else transition["new"]
    if code != expected:
        raise ValueError("dated alias mismatch")
    return "XBSE:"+transition["old"]+"->"+transition["new"]


def settled(lots, day, days, transition):
    """Mechanical T+1 check for reviewed alias, assuming no other events.
    Lots are (purchase session, code, still held shares). Never emits a fill.
    """
    if day not in days:
        raise ValueError("not scheduled")
    qty = 0
    for t, code, units in lots:
        if t not in days or t > day or type(units) is not int or units <= 0:
            raise ValueError("invalid lot")
        alias(code,t,transition)
        if t < day:
            qty += units
    return qty


def halt_at(event, clock):
    """Diagnostic only: absence of a block is not permission to trade."""
    if event["halt_from"] == "open":
        return "halt" if clock == "09:25" else "unknown"
    return "halt" if event["halt_from"] <= clock < event["resume"] else "unknown"


def fee_component(notice_bp, included):
    """Exchange component in bp. Refuse unknown commission bundling."""
    if type(included) is not bool:
        raise ValueError("commission scope unknown")
    return Decimal(0) if included else Decimal(notice_bp)


def audit():
    sources, docs, events = (read(k+".json") for k in
                             ("sources","calendar_evidence","events"))
    if not set(sources) == set(docs) == set(events) == VENUES:
        raise ValueError("venue set")
    report = {}
    for v in sorted(VENUES):
        days = schedule(docs[v],sources[v]["calendar"])
        data = events[v]
        exit_event, other = data["exit"], data["exception"]
        if other["day"] not in days:
            raise ValueError("event off calendar")
        # Public notices do not enumerate a full historical reference set.
        grid = reconcile(None, ())
        report[v] = row = dict(scheduled_sessions=len(days),
            schedule_sha256=sha256("\n".join(days).encode()).hexdigest(),
            route=data["route_kind"], terminal_cash=None,
            earliest_exit_notice_use=next_session(days,exit_event["announced"]),
            security_day_denominator=grid["denominator"], coverage=grid["coverage"], gaps=list(GAPS),
            exchange_component_bps_if_unbundled=str(fee_component(data["fee_notice_bp"],False)))
        if v == "XBSE":
            halt = data["resumption"]
            if halt["start"] not in days or halt["resume"] not in days:
                raise ValueError("unreviewed interval")
            if alias(halt["code"],halt["start"],other) != alias(
                    exit_event["code"],exit_event["last_phase_day"],other):
                raise ValueError("identity break")
            row["retrospective_halt_sessions"] = sum(
                halt["start"]<=t<halt["resume"] for t in days)
            row["earliest_resumption_notice_use"] = next_session(days,halt["announced"])
            before = days[days.index(other["day"])-1]
            row["alias_boundary"] = [before,other["day"]]
            row["same_identity"] = alias(other["old"],before,other) == alias(
                exit_event["code"],other["day"],other)
            n = sum(exit_event["phase_start"]<=t<=exit_event["last_phase_day"] for t in days)
            if n != exit_event["phase_length"]:
                raise ValueError("phase duration disagreement")
            row["phase_sessions"] = n
            row["right_censored"] = exit_event["removed"] > days[-1]
        else:
            row["opening_from_exception_only"] = halt_at(other,"09:25")
            if v == "XSHE":
                # A timetable is not evidence of actual completion.
                row["phase_day_15_if_uninterrupted"] = days[
                    days.index(exit_event["phase_start"])+exit_event["phase_length"]-1]
                row["retrospective_match"] = (row["phase_day_15_if_uninterrupted"]
                                                == exit_event["last_phase_day"])
                row["earliest_confirmation_use"] = next_session(days,exit_event["confirmation"])
            else:
                row["sessions_between_phase_and_removal"] = sum(
                    exit_event["last_phase_day"] < t < exit_event["removed"] for t in days)
    return dict(venues=report, execution_eligible=False, returns=None,
                tested_alpha_count=0, prospective_days=0)


if __name__ == "__main__":
    print(json.dumps(audit(),indent=2))
