"""Coverage only. No price or return fields read."""
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import sys
import zipfile
import re

from form4_acquire import ROOT, QUARTERS, digest
BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE/'next_wave/02_us_ownership'))
import ownership as prior

IDS = dict(prior.CIKS, GOOGL='1652044', **{'BRK-B':'1067983'})
CLOSED = set('2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26 2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25 2026-01-01 2026-01-19'.split())


def calendar():
    import pyarrow.parquet as pq
    path = BASE/'data_cache/open.parquet'
    frozen = json.loads((BASE/'next_wave/02_us_ownership/manifest.json').read_text())
    if digest(path) != frozen['input_sha256']['open.parquet']:
        raise ValueError('calendar source drift')
    dates = [date(2025,1,1)+timedelta(days=i) for i in range(410)]
    expected = [d for d in dates if d.weekday()<5 and str(d) not in CLOSED]
    days = [d.date() for d in pq.read_table(path, columns=['Date'])['Date'].to_pylist()
            if dates[0] <= d.date() <= dates[-1]]
    if days != expected:
        raise ValueError('session gap')
    return days


def register(r, seen, counts):
    doc = r['DOCUMENT_TYPE']
    filed = datetime.strptime(r['FILING_DATE'],'%d-%b-%Y').date()
    if filed.year != 2025:
        return
    if doc != '4':
        counts['amendments'] += int(doc=='4/A')
        return
    c = r['ISSUERCIK'].lstrip('0')
    k = r['ACCESSION_NUMBER']
    symbol = r['ISSUERTRADINGSYMBOL']
    if not re.fullmatch('[0-9]{1,10}',c) or not re.fullmatch('[0-9]{10}-[0-9]{2}-[0-9]{6}',k):
        counts['bad_id'] += 1
        return
    if k in seen:
        if seen[k] != (c,filed,symbol):
            raise ValueError('conflicting accession')
        counts['repeated_accession'] += 1
        return
    seen[k] = c,filed,symbol
    return k


def clusters(events):
    c = Counter(x[0] for x in events)
    n = len(events)
    return dict(events=n, issuers=len(c), entry_days=len({x[1] for x in events}),
                max_cluster=max(c.values(),default=0),
                inverse_hhi=round(n*n/sum(i*i for i in c.values()),3) if n else None)


def describe(filings, days):
    counts = Counter()
    events = list(prior.schedule(filings,days,counts))
    selected = [x for x in events if x[3]]
    return dict(sales=len(filings), removals=counts, baseline=clusters(events),
                candidate=clusters(selected),
                candidate_entry_months=Counter(str(days[e[1]])[:7] for e in selected))


def acceptance(c, panel, shards=()):
    obj = json.loads((ROOT/(c+'.json')).read_text())
    if int(obj['cik']) != int(c):
        raise ValueError('wrong issuer')
    recent = obj['filings']['recent']
    keys = ('accessionNumber','form','filingDate','acceptanceDateTime')
    for shard in shards:
        extra = json.loads((ROOT/shard).read_text())
        for key in keys:
            recent[key].extend(extra[key])
    idx = {}
    for k, form, day, t in zip(*(recent[key] for key in keys),strict=True):
        if form=='4':
            if k in idx:
                raise ValueError('duplicate SEC index')
            idx[k] = day,t
    stats = Counter()
    for k,(issuer,day,_) in panel.items():
        if c != issuer:
            continue
        stats['originals'] += 1
        if k not in idx:
            stats['absent'] += 1
            continue
        filed, stamp = idx[k]
        dt = datetime.fromisoformat(stamp.replace('Z','+00:00'))
        if not dt.tzinfo or filed != str(day):
            raise ValueError('unusable index timestamp')
        local = dt.astimezone(ZoneInfo('America/New_York'))
        stats['matched'] += 1
        stats['different_local_day'] += int(local.date()!=day)
        stats['at_or_after_16_ET'] += int(local.hour>=16)
    return stats


def run():
    inputs = json.loads(Path('sources.json').read_text())
    shards = sorted(n for n in inputs if n.startswith('CIK') and 'sha256' in inputs[n])
    for name, info in inputs.items():
        if 'error' in info:
            continue
        if digest(ROOT/name) != info['sha256']:
            raise ValueError('source drift '+name)
    days = calendar()
    seen, reports, filings = {}, {}, []
    for q in QUARTERS:
        sub, count = {}, Counter()
        with zipfile.ZipFile(ROOT/(q+'.zip')) as z:
            for r in prior.rows(z,'SUBMISSION'):
                key = register(r,seen,count)
                if key:
                    sub[key] = seen[key][:2]
            count['originals'] = len(sub)
            filings.extend(prior.fractions(prior.rows(z,'NONDERIV_TRANS'),sub,count))
        reports[q] = count
    panel = {k:v for k,v in seen.items() if IDS.get(v[2])==v[0]}
    sample = [x for x in filings if x[-1] in panel]
    first = sorted({v[0] for v in panel.values()}, key=int)[:3]
    result = describe(sample,days)
    result.update(originals=len(panel),matched_ids=len({v[0] for v in panel.values()}),
                  unmatched_symbols=sorted(set(IDS)-{v[2] for v in panel.values()}))
    return dict(archives=reports, census=describe(filings,days),panel=result,
                timestamp_check={c:acceptance(c,panel) for c in first},
                extended_19617=acceptance('19617',panel,shards),
                issuer_gate=result['candidate']['issuers']>=30,
                public_dissemination_verified=False, performance=None, decision='DATA_BLOCKED')


if __name__=='__main__':
    print(json.dumps(run(),indent=2,sort_keys=True))
