"""Exhaustively remove one synthetic signal session. No prices or real data."""
from datetime import date, timedelta
import importlib.util
import json
from pathlib import Path
import sys


def module(name):
    path = Path(__file__).with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(name + "_stress", path)
    item = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = item
    spec.loader.exec_module(item)
    return item


def stress():
    f = module("feed12")
    c = module("cn12")
    start = date(2030, 1, 2)
    days = []
    marks = []
    d = start
    while len(days) < 756+6:
        on = d.weekday() < 5 and len(marks) % 47 != 6
        marks.append("1" if on else "0")
        if on:
            days.append(d.isoformat())
        d += timedelta(days=1)
    mask = "".join(marks)
    lo, hi = days[0], days[-1]
    masks = dict(SSE=mask, SZSE=mask)
    hashes = {venue: f.seal([venue, lo, hi, mask]) for venue in masks}
    f.lock_calendar(days, lo, hi, masks, hashes)
    naive = blocked = 0
    for i in range(756):
        broken = days[:i] + days[i+1:]
        naive += broken == sorted(set(broken))
        try:
            f.lock_calendar(broken, lo, hi, masks, hashes)
        except ValueError as err:
            if str(err) != "session_mismatch":
                raise
            blocked += 1
    # Every upper and lower endpoint tested in integer units. This is a
    # software boundary test, not a market-cap or price sample.
    exact = 0
    close = lo + "T15:00:00+08:00"
    for n in range(1, 501):
        x = c.Member("600001","SSE","I",n,True,close)
        for m in ((4*n+4)//5-1, (4*n+4)//5, (5*n)//4, (5*n)//4+1):
            p = c.Member("600002","SSE","I",m,False,close)
            try:
                c.match([x.code], [x,p], close)
                accepted = True
            except ValueError as err:
                if str(err) not in ("incomplete_PIT", "unmatched_block_batch"):
                    raise
                accepted = False
            if accepted != (0.80 <= m/n <= 1.25):
                raise AssertionError("boundary")
            exact += 1
    if (naive, blocked, exact) != (756,756,2000):
        raise AssertionError("unexpected stress result")
    return dict(synthetic=True, deletion_cases=756, naive_missed=naive,
                reconciled_rejections=blocked, matching_boundaries_checked=exact,
                market_observations=0, performance=None)


if __name__ == "__main__":
    if sys.argv[1:] != ["--synthetic"]:
        raise SystemExit(2)
    print(json.dumps(stress(),indent=2))
