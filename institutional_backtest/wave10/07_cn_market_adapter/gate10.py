"""Bounded XSHG event study. Only consumes supplied evidence."""
import json
import importlib.util
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import dataclass
import re

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1]/"next_wave"/HERE.name
spec = importlib.util.spec_from_file_location("old07", OLD/"cn07.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
CAL = ("2024-09-30","2024-10-08","2024-10-09","2024-10-10")
IDS = ("601211", "600837")
FEES = json.loads((OLD/"fixture.json").read_text())["fees"]


@dataclass(frozen=True)
class Evidence:
    symbol: str
    date: str
    known: str | None = None
    source_hash: str | None = None
    listed: bool | None = None
    halted: bool | None = None
    action_clear: bool | None = None
    lower: str | None = None
    upper: str | None = None
    raw_open: str | None = None
    allocation: int | None = None  # signed quantity specifically awarded
    auction_hash: str | None = None

    def timely(self):
        if not self.known or not re.fullmatch("[a-f0-9]{64}", self.source_hash or ""):
            return False
        stamp = datetime.fromisoformat(self.known)
        end = datetime.fromisoformat(self.date+"T09:15:00+08:00")
        return stamp.utcoffset() == timedelta(hours=8) and stamp < end

    def veto(self, n):
        if not self.timely():
            return "unverified_asof"
        s = old.Session(self.date, self.raw_open, self.listed, self.halted,
                        self.action_clear, "bounded", self.lower, self.upper)
        why = s.veto(n > 0)
        if why:
            return why
        if (not re.fullmatch("[a-f0-9]{64}", self.auction_hash or "")
                or type(self.allocation) is not int or self.allocation != n):
            return "unproven_allocation"
        return None


def run(symbol, rows, orders):
    """One net instruction per close. Reject partial awards and implicit rolls."""
    if symbol not in [k+".XSHG" for k in IDS]:
        raise ValueError("outside frozen scope")
    by_day = {r.date:r for r in rows}
    if (len(rows) != len(by_day) or set(by_day)-set(CAL[1:])
            or any(r.symbol != symbol for r in rows)):
        raise ValueError("row key")
    awards = [r.auction_hash for r in rows if r.auction_hash]
    if len(set(awards)) != len(awards):
        raise ValueError("reused order-level allocation evidence")
    pending = {}
    for close, n in orders:
        if close not in CAL[:-1] or type(n) is not int or not n or n % 100:
            raise ValueError("invalid instruction")
        target = CAL[CAL.index(close)+1]
        if target in pending:
            raise ValueError("one instruction per opening auction")
        pending[target] = n
    bars, accepted, verdicts = [], [], {}
    for t in CAL[1:]:
        r = by_day.get(t, Evidence(symbol,t))
        if r.timely():
            bars.append(dict(date=t, raw_open=r.raw_open, listed=r.listed,
                             halted=r.halted, action_clear=r.action_clear,
                             band="bounded", lower=r.lower, upper=r.upper))
        if t in pending:
            n = pending[t]
            why = r.veto(n)
            if why:
                verdicts[t] = why
            else:
                accepted.append([CAL[CAL.index(t)-1],n])
    result = old.replay(symbol, list(CAL), bars, accepted, FEES, slip_bp=10)
    for event in result["events"]:
        verdicts[event["date"]] = event["status"]
    result["decisions"] = dict(sorted(verdicts.items()))
    return result


def audit():
    from probe import URLS
    sources = json.loads((HERE/"sources.json").read_text())
    pins = json.loads((HERE/"first_probe.json").read_text())
    prior = {"prior601211":"9e635ebd72c624653135b0c4bcf380c7bccd137078d1b0218787103722597773",
             "prior600837":"e303965b9b1285a7bad38d20300b48ac93b2f7696ca6fd6b420be2f3d5de9515"}
    for k, url in URLS.items():
        s = sources[k]
        if s["matched"] is not True or s["url"] != url or (
                s["sha256"] != (pins[k][1] if k in pins else prior[k])):
            raise ValueError("manual review required")
    report = {}
    for code in IDS:
        symbol = code+".XSHG"
        # No clock on final notices. Earliest next-session bound lies outside CAL.
        published = sources[code]["url"].split("/")[-2]
        if published < CAL[-1]:
            raise ValueError("review eligibility cutoff")
        rows = [Evidence(symbol, t, source_hash=sources[code]["sha256"])
                for t in CAL[1:]]  # known deliberately null
        # Annotation stays outside eligibility. Prior progress notices have no firm end.
        report[symbol] = dict(disclosure_date=published, retrospective=["halt","halt","resume"],
            decisions=run(symbol, rows, [(t,100) for t in CAL[:-1]])["decisions"])
    statuses = sum(len(x["retrospective"]) for x in report.values())
    blocked = sum(v == "unverified_asof" for x in report.values()
                  for v in x["decisions"].values())
    if blocked != statuses:
        raise ValueError("eligibility leak")
    return dict(report=report, status_days=statuses, complete_days=0, returns=None)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
