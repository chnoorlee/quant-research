"""Bounded SEC reader. No raw responses written."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import time
import urllib.request
import urllib.error

CIK = dict(AAPL=320193, MSFT=789019, AMZN=1018724, GOOGL=1652044,
           META=1326801, NVDA=1045810, TSLA=1318605, V=1403161,
           MA=1141391, UNH=731766)
CFO = 'NetCashProvidedByUsedInOperatingActivities'
NI = 'NetIncomeLoss'
DAY = date.fromisoformat
UA = 'chnoorlee quant-research https://github.com/chnoorlee/quant-research'


def parse(facts, submissions):
    """Yield first published annual scores with exclusive availability dates."""
    groups = defaultdict(list)
    for tag, data in facts['facts']['us-gaap'].items():
        for row in data['units'].get('USD', []):
            if row['form'] == '10-K' and row.get('fp') == 'FY':
                groups[row['accn']].append((tag, row))
    seen = set()
    for acc, rows in sorted(groups.items(), key=lambda p: (min(r['filed'] for _, r in p[1]), p[0])):
        filed, = {r['filed'] for _, r in rows}
        end = max(r['end'] for _, r in rows)
        if end in seen or end > filed or filed > '2025-06-30':
            continue
        seen.add(end)
        if submissions is None:
            cutoff = DAY(filed) + timedelta(days=7)
        else:
            info = submissions.get(acc)
            if not info or info[:3] != ('10-K', filed, end) or not info[3]:
                continue
            accepted = datetime.fromisoformat(info[3].replace('Z', '+00:00'))
            if accepted.tzinfo is None:
                continue
            cutoff = max(DAY(filed), accepted.astimezone(timezone.utc).date())
        fields = defaultdict(set)
        for tag, r in rows:
            if r['end'] != end or tag not in (CFO, NI, 'Assets'):
                continue
            start = r.get('start')
            if tag == 'Assets' and start is None:
                fields[tag].add((None, r['val']))
            elif tag != 'Assets' and start and 350 <= (DAY(end)-DAY(start)).days+1 <= 380:
                fields[tag].add((start, r['val']))
        if any(len(fields[t]) != 1 for t in (CFO, NI, 'Assets')):
            continue
        (s, c), (u, n), (_, a) = (next(iter(fields[t])) for t in (CFO, NI, 'Assets'))
        if s == u and a > 0 and all(map(math.isfinite, [a, c, n])):
            yield dict(end=end, cutoff=cutoff.isoformat(), accession=acc,
                       filed=filed, accepted=info[3] if submissions is not None else None,
                       score=(c-n)/a)


def get(path, log):
    time.sleep(1)
    url = 'https://data.sec.gov/' + path
    record = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
    log.append(record)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}),
                                    timeout=25) as response:
            raw = response.read()
            record.update(status=response.status, sha256=sha256(raw).hexdigest())
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        record['status'] = e.code
        if e.code in (401, 403, 429):
            raise
    except (OSError, ValueError) as e:
        record['error'] = type(e).__name__
    return None


def collect():
    log, panel = [], {}
    for symbol, cik in CIK.items():
        name = f'CIK{cik:010d}'
        try:
            facts = get(f'api/xbrl/companyfacts/{name}.json', log)
            if not facts or int(facts['cik']) != cik:
                continue
            meta = get(f'submissions/{name}.json', log)
            subs = None
            if meta:
                assert int(meta['cik']) == cik
                filings = meta['filings']
                chunks = [filings['recent']]
                for f in filings['files'][:5]:
                    if f['filingTo'] >= '2011-01-01' and f['name'].startswith(name + '-'):
                        chunk = get('submissions/' + f['name'], log)
                        if chunk:
                            chunks.append(chunk)
                subs = {}
                for chunk in chunks:
                    for i, key in enumerate(chunk['accessionNumber']):
                        subs[key] = tuple(chunk[k][i] for k in
                                          ('form','filingDate','reportDate','acceptanceDateTime'))
            panel[symbol] = list(parse(facts, subs))
            print(symbol, len(panel[symbol]), flush=True)
        except urllib.error.HTTPError:
            break
    return log, panel


if __name__ == '__main__':
    log, panel = collect()
    with open('sources.json','w') as f:
        json.dump(log, f, indent=2)
    with open('.scores.json','w') as f:
        json.dump(panel, f)
