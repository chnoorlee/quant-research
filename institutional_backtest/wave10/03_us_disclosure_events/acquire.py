"""Bounded SEC metadata audit. No prices."""
import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parents[1]/'next_wave'/ROOT.name
PLAN = json.loads((ROOT/'preregistration.json').read_text())
GROUPS = PLAN['groups']
OLD_DATA = json.loads((OLD/'evidence.json').read_text())
OLD_IDS = json.loads((OLD/'preregistration.json').read_text())['universe']
NEW_IDS = {k:v for g in GROUPS.values() for k,v in g.items()}
HOLIDAYS = """2022-12-26 2023-01-02 2023-01-16 2023-02-20 2023-04-07 2023-05-29 2023-06-19 2023-07-04 2023-09-04 2023-11-23 2023-12-25
2024-01-01 2024-01-15 2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04 2024-09-02 2024-11-28 2024-12-25
2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26 2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03"""
DAYS = pd.bdate_range('2022-12-01','2026-07-15').difference(pd.to_datetime(HOLIDAYS.split()))
HALF = set('2023-07-03 2023-11-24 2024-07-03 2024-11-29 2024-12-24 2025-07-03 2025-11-28 2025-12-24'.split())
CLOSE = pd.DatetimeIndex([d+pd.Timedelta(hours=13 if str(d.date()) in HALF else 16)
                          for d in DAYS]).tz_localize('America/New_York')


def slot(ts, date):
    t = pd.Timestamp(ts)
    if pd.isna(t) or t.tzinfo is None or pd.isna(pd.Timestamp(date)):
        raise ValueError('invalid clock')
    return int(max(CLOSE.searchsorted(t+pd.Timedelta(hours=1)), DAYS.searchsorted(date)))


def extract(f, old):
    start, stop, end = ('2022-12-01','2026-01-01','2026-01-01') if old else (
        '2025-12-01','2026-07-01','2026-07-15')
    if min(f['filingDate']) > start or max(f['filingDate']) < end:
        raise ValueError('coverage')
    seen, any8, events = {}, set(), []
    processed = set()
    dup = 0
    keys = ['accessionNumber','form','items','acceptanceDateTime','filingDate']
    for acc, form, items, ts, date in zip(*(f[k] for k in keys), strict=True):
        row = form, items, ts, date
        if not acc or seen.setdefault(acc,row) != row:
            raise ValueError('conflicting or blank accession')
        if form not in ('8-K','8-K/A') or not start <= date < stop:
            continue
        i = slot(ts,date)
        if i >= DAYS.searchsorted(stop):
            continue
        if acc in processed:
            dup += 1
            continue
        processed.add(acc)
        any8.add(i)
        if form == '8-K' and '2.02' in [x.strip() for x in items.split(',')]:
            events.append(i)
    return dict(any8=sorted(any8), events=sorted(events), duplicates=dup)


def fetch():
    out = {}
    for old, names in [(True, OLD_DATA['result']['covered']), (False, NEW_IDS)]:
        for name in names:
            cik = (OLD_IDS if old else NEW_IDS)[name]
            url = f'https://data.sec.gov/submissions/CIK{cik:010}.json'
            meta = out[name] = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
            try:
                req = urllib.request.Request(url,headers={'User-Agent':
                    'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
                with urllib.request.urlopen(req,timeout=20) as response:
                    raw = response.read()
                meta['sha256'] = hashlib.sha256(raw).hexdigest()
                data = json.loads(raw)
                if int(data['cik']) != cik or name not in data['tickers']:
                    raise ValueError('identity')
                f = data['filings']['recent']
                meta.update(first=min(f['filingDate']),last=max(f['filingDate']))
                meta.update(extract(f,old))
            except (ValueError,KeyError,OSError,TypeError) as e:
                meta['error'] = str(e)
                if getattr(e,'code',None) in (403,429):
                    return out
            print(name,meta.get('error',len(meta.get('events',[]))),flush=True)
            time.sleep(1)
    return out


if __name__ == '__main__':
    import sys
    with open(sys.argv[1],'x') as stream:
        json.dump(fetch(),stream,indent=2)
