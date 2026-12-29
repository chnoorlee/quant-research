"""CN12 offline research gates. No credentials, network, transactions or signals."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from collections import Counter
import json
import re

CN = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent
EVIDENCE = ("license", "calendar", "census", "plan", "filing", "capture", "member",
            "board_status", "prior_versions", "independent_audit")


def stamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?\+08:00",value):
        raise ValueError("exact Shanghai timestamp required")
    return datetime.fromisoformat(value)


def positive(x):
    return type(x) is int and x > 0


def digest(x):
    return isinstance(x,str) and bool(re.fullmatch("[0-9a-f]{64}",x)) and len(set(x)) > 1


def sessions(rows):
    """Continuous civil-day schedule. No weekend inference for weekdays."""
    dates = []
    prev = None
    for row in rows:
        d = date.fromisoformat(row["day"])
        if row["day"] != d.isoformat() or (prev and d-prev != timedelta(days=1)):
            raise ValueError("calendar gap/order")
        prev = d
        if type(row["open"]) is not bool or (row["open"] and d.weekday() > 4):
            raise ValueError("calendar state")
        if row["open"]:
            dates.append(d)
    return dates


def window(event, calendar):
    """Audit a proposed event, returning a timing check only, never an order."""
    try:
        return _window(event,calendar)
    except (ValueError, TypeError, OverflowError, IndexError, KeyError, AttributeError):
        return "missing_or_invalid"


def _window(e, calendar):
    if e["stage"] != "first_actual" or e["purpose"] != "cancel_only" or e["method"] != "central_bid":
        return "ineligible"
    if not positive(e["repurchased"]) or not positive(e["paid_fen"]):
        return "no_actual_purchase"
    if (e["board"] != "SSE_MAIN_A" or not positive(e["age"]) or e["age"] < 120
            or e["risk"] is not False or e["regime"] != "ordinary"):
        return "universe"
    if not e["issuer"] or not e["plan_id"] or not all(digest(e["hashes"][k]) for k in EVIDENCE):
        return "lineage"
    if e["first_version"] is not True or e["conflict"] is not False:
        return "vintage"
    pub, version, seen = map(stamp, [e["published"],e["version"],e["captured"]])
    actual=stamp(e["actual_at"])
    filing=date.fromisoformat(e["filing_day"])
    if filing!=pub.date() or actual>pub or e["phase"]!="continuous":
        return "execution_time"
    if not pub <= version <= seen or stamp(e["plan_known"]) > actual:
        return "time_order"
    ready = seen + timedelta(minutes=60)
    dates = sessions(calendar)
    if actual.date() not in dates:
        return "actual_session_missing"
    if date.fromisoformat(calendar[0]["day"]) > pub.date():
        return "left_truncated"
    i = next((j for j,d in enumerate(dates) if datetime.combine(d,time(15),CN)>ready),None)
    if i is None or len(dates) <= i+6:
        return "right_truncated"
    t = dates[i]
    if pub.year < 2027 or t.year not in (2027,2028,2029):
        return "historical_only"
    if stamp(e["universe_known"]) >= datetime.combine(t,time(15),CN):
        return "late_universe"
    if dates[i+6].year != t.year:
        return "purge"
    if t.year > 2027:
        if date.fromisoformat(calendar[0]["day"]) > date(t.year,1,1):
            return "embargo_unknown"
        if sum(d.year == t.year for d in dates[:i]) < 5:
            return "embargo"
    return t,dates[i+1],dates[i+6]


def allocation(row, side, remaining, day):
    """Conditionally validate reported opening auction evidence. Never infer fills."""
    try:
        if side not in ("buy","sell") or not positive(remaining) or remaining > 100:
            return None
        if side == "buy" and remaining != 100:
            return None
        if (not digest(row["receipt"]) or not digest(row["status_digest"])
                or row["day"] != day.isoformat() or row["actions"] != "clear"
                or row["residual_cancelled"] is not True):
            return None
        at = stamp(row["status_known"])
        if at.date()!=day or at.time() >= time(9,15):
            return None
        if stamp(row["observed_at"])!=datetime.combine(day,time(9,25),CN):
            return None
        qty = row["award"]
        if type(qty) is not int or not 0 <= qty <= remaining:
            return None
        if row["state"] == "halt":
            return 0 if qty == 0 and row["auction_fen"] is None else None
        if row["state"]!="regular" or row["source"]!="opening_auction":
            return None
        lo,px,hi = (row[k] for k in ("lower","auction_fen","upper"))
        if not all(positive(x) for x in (lo,px,hi)) or hi-lo < 2 or not lo<=px<=hi:
            return None
        if qty and (px > hi-1 if side=="buy" else px < lo+1):
            return None
        return qty
    except (KeyError,ValueError,TypeError):
        return None


def cost_fen(notional,side,impact=5):
    if not positive(notional) or side not in ("buy","sell") or impact not in (0,5,10,25,50):
        raise ValueError("invalid cost")
    def bp(b):
        return int((Decimal(notional)*Decimal(str(b))/10000).quantize(Decimal(1),rounding=ROUND_HALF_UP))
    return max(500,bp(5))+bp("0.1")+(bp(5) if side=="sell" else 0)+bp(impact)


def read(name):
    return json.loads((ROOT / (name+".json")).read_text())


def report():
    a,b = read("provenance"),read("repaired")
    if len(a)!=2 or len(b)!=2 or [r["key"] for r in b]!=["first","result"]:
        raise ValueError("pair missing")
    for x,y in zip(a,b):
        if not digest(x["sha256"]) or any(x[k]!=y[k] for k in ("key","url","sha256")):
            raise ValueError("changed inputs")
    f,r = [x["features"] for x in b]
    if not (f["issuer"] and f["first_id"] and f["positive_qty_verified"] and f["first_heading"]
            and r["issuer"] and r["result_id"] and r["result_heading"] and not r["first_id"]
            and r["cites_first"] and r["dec12_direct"] and r["dec13_direct"]):
        raise ValueError("recheck manual annotation")
    counts = {}
    for name in ("discovery","diagnostic"):
        rows=read(name)["first_six"]
        if len(rows)!=6 or len(set(x["url"] for x in rows))!=6:
            raise ValueError("search sample changed")
        counts[name]=dict(Counter(x["screen"] for x in rows))
    return dict(screened=counts, same_pdf_pairs=2,
                first_id_matches_before=sum(x["features"]["first_id"] for x in a),
                first_id_matches_after=sum(x["features"]["first_id"] for x in b),
                linked_first_filing=1, conflicting_disclosure_dates=True,
                verified_publication_times=0, executable_paths=0,
                prospective_days=0, net_excess=None,p_value=None,alpha_found=False,
                status="data_blocked")


if __name__=="__main__":
    print(json.dumps(report(),indent=2))


def audit_path(e,calendar,receipts,used):
    """Audit an already recorded long path through its final receipt, no prices inferred."""
    schedule=window(e,calendar)
    if isinstance(schedule,str):
        return schedule
    t,buy,due=schedule
    dates=sessions(calendar)
    holdings=0
    local=set()
    fee={k:0 for k in (0,5,10,25,50)}
    for d in dates[dates.index(buy):]:
        if d.year!=t.year:
            return "purge_pending_settlement"
        if d>buy:
            state=e.get("holding_states",{}).get(d.isoformat())
            if not isinstance(state,dict) or state.get("action")!="clear" or not digest(state.get("hash")):
                return "unresolved_holding_state"
            if state.get("state") not in ("regular","halt"):
                return "unresolved_holding_state"
            if d<due:
                continue
        row=receipts.get(d.isoformat())
        if not isinstance(row,dict) or row.get("issuer")!=e["issuer"] or row.get("plan_id")!=e["plan_id"]:
            return "missing_receipt"
        if d>buy and row.get("state")!=state["state"]:
            return "state_mismatch"
        side="buy" if d==buy else "sell"
        if row.get("side")!=side:
            return "side"
        qty=allocation(row,side,100 if d==buy else holdings,d)
        if qty is None:
            return "invalid_allocation"
        ref=row["receipt"]
        if ref in used or ref in local:
            return "duplicate_receipt"
        local.add(ref)
        if qty:
            for impact in fee:
                fee[impact]+=cost_fen(qty*row["auction_fen"],side,impact)
        holdings+=qty if d==buy else -qty
        if not holdings:
            if len(receipts)!=len(local):
                return "extra_receipt"
            used.update(local)
            return dict(signal=t,end=due if d==buy else d,fee_fen=fee,zero_fill=d==buy)
    return "unresolved_inventory"


def audit_batch(events,calendar):
    """No silently discarded rows. Input needs external PIT and action audit."""
    used,plans,last,rows=set(),set(),{},[]
    if not events:
        return "empty"
    try:
        for e,receipts in events:
            key=(e["issuer"],e["plan_id"])
            if key in plans:
                return "duplicate_plan"
            plans.add(key)
            row=audit_path(e,calendar,receipts,used)
            if isinstance(row,str):
                return row
            if rows and row["signal"]<rows[-1]["signal"]:
                return "unsorted"
            if row["signal"]<=last.get(key[0],date.min):
                return "overlap"
            if not row["zero_fill"]:
                last[key[0]]=row["end"]
            rows.append(row)
    except (KeyError,TypeError,ValueError,AttributeError,IndexError):
        return "invalid_batch"
    return rows
