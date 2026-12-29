"""Offline local CSV audit. No data transport or trading interfaces."""
import csv
import io
import json
import re
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
from collections import Counter

FIELDS = {
    "calendar": "day open_day",
    "universe": "sid listed delisted",
    "panel": ("sid day board member member_known state known published vintage raw_open raw_close "
              "lower upper rule action cash_ps ratio terminal signal qty lot "
              "commission minimum transfer stamp auction award receipt")
}
FILES = ["mapping.json"] + [k+".csv" for k in FIELDS]


def require(ok, reason="invalid_schema"):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs))
    return d


def mapped(blob, table, config):
    mapping = config[table]
    fields = FIELDS[table].split()
    require(set(mapping) == set(fields))
    names = list(mapping.values())
    require(len(set(names)) == len(names) and all(names))
    reader = csv.reader(io.StringIO(blob.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader)
    require(len(header) == len(set(header)) and set(names) <= set(header))
    indexes = [header.index(mapping[k]) for k in fields]
    for row in reader:
        require(len(row) == len(header))
        yield dict(zip(fields, (row[i] for i in indexes)))


def day(s):
    d = date.fromisoformat(s)
    require(d.isoformat() == s)
    return d


def num(s):
    require(re.fullmatch(r"(0|[1-9][0-9]{0,10})(\.[0-9]{1,8})?", s))
    return Decimal(s)


def integer(s):
    require(re.fullmatch("-?[0-9]{1,10}", s))
    return int(s)


def cost(value, sell, rates):
    c, m, t, tax = rates
    return sum(x.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
               for x in (max(m, value*c), value*t, value*tax if sell else Decimal(0)))


def known_time(value):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+08:00", value))
    require("T00:00:00" not in value)
    return datetime.fromisoformat(value)


def check(r, previous, holdings, receipts, charges):
    """Return diagnostic and end inventory. Unknown inventory never resets."""
    d = r["day"]
    cutoff = datetime.fromisoformat(d+"T09:15:00+08:00")
    if not all(r[k] for k in ("published","vintage","known")):
        return "missing_version", None
    require(all("T" in r[k] for k in ("published","vintage","known")))
    times = [known_time(r[k]) for k in ("published","vintage","known")]
    require(all(t.utcoffset() == timedelta(hours=8) for t in times))
    if not times[0] <= times[1] <= times[2] < cutoff:
        return "late_version", None
    require(r["member"] in ("0","1"))
    require(r["board"] in {"MAIN","STAR","GEM","BSE"})
    venue = r["sid"].split(".")[1]
    require(venue in {"MAIN":["XSHG","XSHE"],"STAR":["XSHG"],
                      "GEM":["XSHE"],"BSE":["XBSE"]}[r["board"]])
    if not r["cash_ps"] or not r["ratio"] or r["action"] != "clear" or num(r["cash_ps"]) != 0 or num(r["ratio"]) != 1:
        return "rights_review", None
    if holdings is None:
        return "unresolved_inventory", None
    if r["state"] == "halt":
        require(not any(r[k] for k in ("raw_open","auction","receipt","award")))
        return "halt", holdings
    require(r["state"] in ("active","resume"))
    op, close = map(num,(r["raw_open"],r["raw_close"]))
    require(min(op,close)>0 and all(x*100 == int(x*100) for x in (op,close)))
    if r["rule"] != "bounded" or not r["upper"] or not r["lower"]:
        return "unsupported_band", None
    lo, hi = num(r["lower"]), num(r["upper"])
    require(all(x*100 == int(x*100) for x in (lo, hi)))
    require(0 < lo < hi and lo <= op <= hi and lo <= close <= hi)
    n = integer(r["qty"])
    if not n:
        require(not any(r[k] for k in ("award","receipt","auction","signal")))
        return "no_request", holdings
    if r["signal"] != previous or not previous:
        return "not_next_open", None
    if not r["member_known"]:
        return "missing_member_clock", None
    member_time = known_time(r["member_known"])
    if (member_time.utcoffset() != timedelta(hours=8) or
            member_time >= datetime.fromisoformat(previous+"T15:00:00+08:00")):
        return "late_member", None
    lot = integer(r["lot"])
    require(lot > 0 and n % lot == 0)
    if n > 0 and r["member"] != "1":
        return "outside_universe", None
    if n < -holdings:
        return "t1_or_short", None
    if (n > 0 and op == hi) or (n < 0 and op == lo):
        return "limit", None
    if not all(r[k] for k in ("commission","minimum","transfer","stamp")):
        return "missing_rates", None
    rates = [num(r[k]) for k in ("commission","minimum","transfer","stamp")]
    require(all(0 < rates[i] < 1 for i in (0,2,3)))
    if not all(r[k] for k in ("auction","award","receipt")):
        return "missing_award", None
    require(num(r["auction"]) == op and integer(r["award"]) == n)
    require(re.fullmatch("[a-f0-9]{64}",r["receipt"]) and r["receipt"] not in receipts)
    receipts.add(r["receipt"])
    charges.append(cost(abs(n)*op,n<0,rates))
    return "matched_fields_only", holdings+n


def audit(blobs):
    cfg = json.loads(blobs["mapping.json"], object_pairs_hook=unique)
    def table(k):
        return mapped(blobs[k+".csv"], k, cfg)
    start, end = day(cfg["start"]), day(cfg["end"])
    dates = []
    cursor = start
    for c in table("calendar"):
        require(day(c["day"]) == cursor and c["open_day"] in ("0","1"))
        if c["open_day"] == "1":
            require(cursor.weekday()<5)
            dates.append(c["day"])
        cursor += timedelta(days=1)
    require(cursor == end+timedelta(days=1) and dates)
    panel = table("panel")
    seen, receipts, counts, charges = set(), set(), Counter(), []
    claimed = set()
    for u in table("universe"):
        sid = u["sid"]
        require(re.fullmatch(r"[0-9]{6}\.(XSHG|XSHE|XBSE)",sid) and sid not in seen)
        seen.add(sid)
        first = day(u["listed"])
        last = day(u["delisted"]) if u["delisted"] else date.max
        require(first <= last)
        inventory = 0
        previous = None
        for d in dates:
            if not first <= day(d) <= last:
                continue
            r = next(panel,None)
            require(r and (r["sid"],r["day"]) == (sid,d), "grid_gap")
            if r["receipt"]:
                require(r["receipt"] not in claimed)
                claimed.add(r["receipt"])
            if day(d) == last:
                require(r["state"] == "delisted" and r["qty"] == "0" and not any(
                    r[k] for k in ("award","receipt","auction","signal")))
                if r["terminal"]:
                    num(r["terminal"])
                why = "terminal_review" if r["terminal"] else "missing_terminal"
            else:
                why, inventory = check(r, previous, inventory, receipts, charges)
            counts[why] += 1
            previous = d
    require(seen and counts and next(panel,None) is None)
    return dict(counts=dict(counts), matched_fee_check_cny=str(sum(charges)) if charges else None, execution_verified=False, pit_verified=False,
                input_sha256={k:sha256(blobs[k]).hexdigest() for k in FILES},
                code_sha256=sha256(Path(__file__).read_bytes()).hexdigest())


if __name__ == "__main__":
    sys.exit(2)  # File access is reserved for the signed local driver.
