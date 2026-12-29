"""US equity calendar for this frozen study only. No trading signals emitted."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
CLOSED = {'2026-06-19','2026-07-03','2026-09-07','2026-11-26'}
DAYS = tuple(d for k in range(198) if
             (d := date(2026,6,1)+timedelta(days=k)).weekday() < 5 and d.isoformat() not in CLOSED)
BEGIN = DAYS.index(date(2026,7,1))
END = DAYS.index(date(2026,11,30))


def bell(i):
    d = DAYS[i]
    return datetime.combine(d,time(13 if d == date(2026,11,27) else 16),NY)


def parse(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError('offset missing')
    return t


def align(row, *, proxy=False, published=None, received=None):
    accepted = parse(row[3])
    floor = date.fromisoformat(row[2])
    if proxy:
        if published or received:
            raise ValueError('mixed time sources')
        latest = accepted
    else:
        if not published or not received:
            raise ValueError('first publication and receipt required')
        latest = parse(received)
        if not accepted <= parse(published) <= latest:
            raise ValueError('clock order')
    ready = latest + timedelta(minutes=60)
    for i,d in enumerate(DAYS):
        if d >= floor and bell(i) >= ready:
            return i
    raise ValueError('outside frozen calendar')


def qualifies(row):
    tokens = set(row[4])
    return row[1]=='8-K' and '2.03' in tokens and tokens.isdisjoint({'1.03','2.02','2.04'})


def candidates(rows, issuers):
    by_id = {}
    signals = []
    any8 = {}
    for name,r in rows.items():
        if r.get('identity') is not True or 'error' in r:
            continue
        any8[name] = set()
        for row in r['records']:
            acc = row[0]
            if acc in by_id:
                raise ValueError('shared accession')
            by_id[acc] = name
            i = align(row,proxy=True)
            any8[name].add(i)
            if qualifies(row) and i <= END:
                signals.append((i,issuers[name],acc,name,row))
    return sorted(signals),any8


def match(signals, any8):
    prev = {}
    matched = []
    suppressed = unmatched = 0
    for i,_,acc,n,row in sorted(signals):
        if i - prev.get(n,-100) < 10:
            suppressed += int(i >= BEGIN)
            continue
        prev[n] = i
        if i < BEGIN:
            continue
        peers = sorted(p for p,dates in any8.items()
                       if p!=n and dates.isdisjoint(range(i-10,i+1)))
        if len(peers)<4:
            unmatched += 1
            continue
        matched.append((i,n,acc,peers))
    return matched,suppressed,unmatched
