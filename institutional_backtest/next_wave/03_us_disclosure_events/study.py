"""Research only. Run from this directory. No raw data persisted."""
import argparse
import hashlib
import json
import math
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / 'preregistration.json').read_text())
EARLY = set('2023-07-03 2023-11-24 2024-07-03 2024-11-29 2024-12-24 2025-07-03 2025-11-28 2025-12-24'.split())
NY = 'America/New_York'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def submissions(cik, meta):
    url = f'https://data.sec.gov/submissions/CIK{cik:010}.json'
    meta.update(url=url, requested=now())
    req = urllib.request.Request(url, headers={
        'User-Agent': 'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
    with urllib.request.urlopen(req, timeout=25) as response:
        raw = response.read()
    data = json.loads(raw)
    if int(data['cik']) != cik:
        raise ValueError('CIK mismatch')
    f = data['filings']['recent']
    first, last = min(f['filingDate']), max(f['filingDate'])
    meta.update(received=now(), sha256=digest(raw), first=first, last=last)
    if first > '2022-12-01' or last < '2026-01-01':
        raise ValueError('incomplete coverage')
    return f


def signal(days, accepted, filing):
    ts = pd.Timestamp(accepted)
    if ts.tzinfo is None:
        raise ValueError('missing timezone')
    seen = (ts + pd.Timedelta(hours=1)).tz_convert(NY)
    date = max(pd.Timestamp(filing), pd.Timestamp(seen.date()))
    i = int(days.searchsorted(date))
    if i < len(days):
        h = 13 if str(days[i].date()) in EARLY else 16
        if seen > (days[i] + pd.Timedelta(hours=h)).tz_localize(NY):
            i += 1
    return i


def classify(f, days):
    seen, any8, events = set(), set(), []
    fields = ['accessionNumber', 'form', 'items', 'acceptanceDateTime', 'filingDate']
    for acc, form, items, ts, date in zip(*(f[k] for k in fields), strict=True):
        if form not in ('8-K', '8-K/A') or acc in seen or not '2022-12-01' <= date < '2026':
            continue
        seen.add(acc)
        i = signal(days, ts, date)
        any8.add(i)
        if form == '8-K' and '2.02' in [s.strip() for s in items.split(',')]:
            events.append(i)
    return any8, sorted(events)


def match(days, records):
    grouped, stats = defaultdict(list), Counter(events=0, overlaps=0, unmatched=0)
    for name, (_, events) in records.items():
        prev = -100
        for i in events:
            if days[i].year > 2025:
                continue
            inside = days[i].year >= 2023
            stats['events'] += int(inside)
            if i - prev < 5:
                stats['overlaps'] += int(inside)
                continue
            prev = i
            if inside:
                grouped[i].append(name)
    pairs = {}
    for i, names in sorted(grouped.items()):
        peers = [n for n, (any8, _) in records.items() if any8.isdisjoint(range(i-5, i+1))]
        if peers:
            pairs[i] = names, peers
        else:
            stats['unmatched'] += len(names)
    return pairs, dict(stats)


def prices(meta):
    frames = {}
    for cache, names in [('data_cache', list(PLAN['universe'])), ('sector_data_cache', ['SPY', 'XLK'])]:
        path = HERE.parents[1] / cache
        meta[cache] = {'downloaded': json.loads((path/'manifest.json').read_text())['downloaded_at_utc']}
        for field in ['open', 'volume']:
            file = path / (field + '.parquet')
            meta[cache][file.name] = digest(file.read_bytes())
            df = pd.read_parquet(file).loc['2022-12':'2026-01', names]
            if frames and not df.index.equals(next(iter(frames.values())).index):
                raise ValueError('session mismatch')
            frames[cache, field] = df
    return tuple(pd.concat([v for (_, k), v in frames.items() if k == field], axis=1)
                 for field in ['open', 'volume'])


def contrast(op, vol, i, names, peers):
    cols = names + peers + ['SPY', 'XLK']
    at = [i+1, i+6]
    for frame in (op, vol):
        a = frame.iloc[at][cols].to_numpy()
        if not (np.isfinite(a) & (a > 0)).all():
            raise ValueError('unusable fill proxy')
    r = op.iloc[i+6][cols] / op.iloc[i+1][cols] - 1
    return [r[names].mean(), r[peers].mean(), r.SPY, r.XLK]


def infer(series):
    mu = series.mean()
    z = (series - mu).reindex(range(min(series.index), max(series.index)+1), fill_value=0).to_numpy()
    var = z @ z + 2 * sum((1-k/11)*(z[k:] @ z[:-k]) for k in range(1, 11))
    se = math.sqrt(max(0., var)) / len(series)
    if not se:
        raise ValueError('degenerate HAC')
    p = math.erfc(mu/se/math.sqrt(2))/2
    return dict(se=se, ci95=[mu-1.96*se, mu+1.96*se], p=p, bh=p, bonf43=min(1., 43*p))


def summarize(df):
    return dict(dates=len(df), gross=df.mean().to_dict(),
                net_minus_peer={str(b): (df.event-df.peer).mean()-2*b/10000 for b in [0,5,10,25,50]},
                net_minus_spy=(df.event-df.SPY).mean()-.002,
                net_minus_xlk=(df.event-df.XLK).mean()-.002)


def run(meta, out):
    op, vol = prices(meta)
    days = op.index
    records = {}
    for name, cik in PLAN['universe'].items():
        info = meta[name] = {}
        try:
            records[name] = classify(submissions(cik, info), days)
        except (OSError, ValueError, KeyError) as exc:
            info['excluded'] = str(exc)
            if getattr(exc, 'code', None) in (403, 429):
                raise ValueError('SEC request refused, stopped') from exc
        print(name, info.get('excluded', 'covered'), flush=True)
        time.sleep(1)
    pairs, out['counts'] = match(days, records)
    out['covered'] = list(records)
    if not pairs:
        raise ValueError('no matched dates')
    df = pd.DataFrame([contrast(op, vol, i, *pair) for i, pair in pairs.items()],
                      index=list(pairs), columns=['event','peer','SPY','XLK'])
    veto = days[df.index].year == 2025
    if not veto.any() or veto.all():
        raise ValueError('missing phase')
    out.update(pooled=summarize(df), development=summarize(df[~veto]), veto=summarize(df[veto]),
               hac=infer(df.event-df.peer-.002), multi_name_dates=sum(len(a)>1 for a,b in pairs.values()),
               overlapping_date_pairs=sum(0<j-i<5 for i in pairs for j in pairs))
    reject = (len(df)<30 or out['hac']['bonf43']>=.05 or
              any(out[k]['net_minus_peer']['10']<=0 for k in ['development','veto']))
    out['status'] = 'rejected' if reject else 'historical_exploratory'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path, help='new JSON evidence file')
    target = parser.parse_args().output
    if target.exists():
        parser.error('use a new output filename')
    evidence = dict(start=now(), sources={}, result=dict(id=PLAN['id'], alpha_found=False))
    try:
        run(evidence['sources'], evidence['result'])
    except ValueError as exc:
        evidence['result'].update(status='blocked', reason=str(exc))
    evidence['end'] = now()
    with target.open('x') as stream:
        json.dump(evidence, stream, indent=2, allow_nan=False)
    print(evidence['result'])
    if evidence['result']['status'] == 'blocked':
        raise SystemExit(2)
