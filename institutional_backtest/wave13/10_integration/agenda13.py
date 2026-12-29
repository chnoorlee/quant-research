"""Render pinned local observation windows. No daemon, command execution or networking."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe13 import HOME, pin, calendar, check

CFTC = "830fecaf650ffed7f2949a5bb811f794a8989b5f1b462dc25610c1ae5394a280"
CPI = "0d320c3a8585b2e0c7aa3f816b06aba91e27da95167f60fd1c4abb3434ebdad2"


def peer(name, siblings):
    return (HOME.parents[3]/name/"institutional_backtest/wave13"/name
            if siblings else HOME.parent/name)


def agenda(siblings=False):
    cftc = pin(peer("04_cftc_prospective", siblings)/"check_times.json", CFTC)
    cpi = pin(peer("05_bls_prospective", siblings)/"schedule.json", CPI)
    rows = []

    def add(kind, key, start, target, end, inclusive=False):
        a, b, c = map(datetime.fromisoformat, (start, target, end))
        check(all(x.utcoffset() == timedelta(0) for x in (a,b,c)) and a <= b < c, "clock drift")
        rows.append(dict(source=kind, step=key, earliest_utc=start, target_utc=target,
                         target_beijing=b.astimezone(ZoneInfo("Asia/Shanghai")).isoformat(),
                         end_utc=end, inclusive_end=inclusive))

    for row in cftc:
        add("CFTC", str(row["slot"]), row["utc"], row["utc"], row["close_utc"])
    for job in cpi["jobs"]:
        add("BLS_CPI", job["command"].split()[-1], job["start"],
            job["recommended"], job["end_exclusive"])
    for slot in calendar():
        planned = datetime.fromisoformat(slot["start"])+timedelta(minutes=1)
        add("BLS_EMPLOYMENT", slot["reference"], slot["start"],
            planned.isoformat(), slot["end"], True)
    rows.sort(key=lambda r:r["target_utc"])
    check(len(rows)==71 and len({(r["source"], r["step"]) for r in rows})==71, "duplicate")
    return rows


def upcoming(rows, now):
    check(now.tzinfo is not None, "use timezone")
    result = {}
    for row in rows:
        end = datetime.fromisoformat(row["end_utc"])
        if now > end or (now == end and not row["inclusive_end"]):
            continue
        active = now >= datetime.fromisoformat(row["earliest_utc"])
        result.setdefault(row["source"], dict(**row, review_window_open=active))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--siblings", action="store_true")
    parser.add_argument("--next", action="store_true")
    args = parser.parse_args()
    rows = agenda(args.siblings)
    print(json.dumps(dict(installed=False, independently_witnessed=0,
                          windows=upcoming(rows, datetime.now(timezone.utc)) if args.next else rows),
                     indent=2))
