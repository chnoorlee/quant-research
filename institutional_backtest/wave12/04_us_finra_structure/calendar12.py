"""Scheduled constraints, not proof of trading sessions or actual publication."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
# Wednesday subset from CFTC Release Schedule. Calendar snapshot 2026-12-29.
WED = (
    (6,13,20,27), (3,10,17,24), (3,10,17,24,31), (7,14,21,28),
    (5,12,19,26), (2,9,16,23,30), (7,14,21,28), (4,11,18,25),
    (1,8,15,22,29), (6,13,20,27), (3,10,17,24), (1,8,15,22,29)
)
HOLIDAYS = {date(2027,m,d) for m,d in [(1,1),(1,18),(2,15),(3,26),(5,31),(6,18),
                                        (7,5),(9,6),(11,25),(12,24)]}


def clock(d, hour, minute):
    return datetime(d.year,d.month,d.day,hour,minute,tzinfo=ET)


def next_open(d):
    d += timedelta(days=1)
    while d.weekday()>=5 or d in HOLIDAYS:
        d += timedelta(days=1)
    return clock(d,9,30)


def schedule():
    days = [date(2027,m,d) for m,month in enumerate(WED,1) for d in month]
    if days != [date(2027,1,6)+timedelta(weeks=i) for i in range(52)]:
        raise ValueError('official calendar mismatch')
    out = []
    for i,day in enumerate(days,1):
        asof = day-timedelta(days=2)
        out.append(dict(slot=i, split='diagnostic' if i<=26 else 'embargo' if i==27 else 'veto',
                        asof=asof.isoformat(), holiday_monday=asof in HOLIDAYS,
                        scheduled=clock(day,15,30).isoformat(), close=clock(day,16,0).isoformat(),
                        earliest=next_open(day).isoformat(), exit=next_open(day+timedelta(days=7)).isoformat()))
    return out
