"""Public SEC file metadata only. No downloaded documents are stored."""
import hashlib
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
PLAN = json.loads((BASE/'preregistration.json').read_text())
ISSUERS = PLAN['issuers']
UA = 'chnoorlee quant-research https://github.com/chnoorlee/quant-research'


def now():
    return datetime.now(timezone.utc).isoformat()


def read_public(url, evidence):
    evidence.update(requested=now(),url=url)
    time.sleep(1.5)
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}), timeout=25) as r:
        data = r.read()
        evidence.update(received=now(),status=r.status,sha256=hashlib.sha256(data).hexdigest())
    return data


def reduce_rows(f):
    events = []
    seen = {}
    duplicates = 0
    keys = ['accessionNumber','form','filingDate','acceptanceDateTime','items']
    for acc,form,day,stamp,items in zip(*(f[k] for k in keys),strict=True):
        if form not in ('8-K','8-K/A'):
            continue
        datetime.strptime(day,'%Y-%m-%d')
        if not '2026-06-01' <= day <= '2026-11-30':
            continue
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',acc):
            raise ValueError('bad accession')
        tokens = sorted(x.strip() for x in items.split(','))
        if not all(re.fullmatch(r'\d+\.\d{2}',t) for t in tokens):
            raise ValueError('item missing or malformed')
        if not stamp.endswith('Z'):
            raise ValueError('UTC required')
        accepted = datetime.fromisoformat(stamp[:-1]+'+00:00')
        row = [acc,form,day,accepted.isoformat(),tokens]
        if acc in seen:
            if seen[acc] != row:
                raise ValueError('accession conflict')
            duplicates += 1
            continue
        seen[acc] = row
        events.append(row)
    return sorted(events),duplicates


def collect():
    output = {}
    for ticker,cik in ISSUERS.items():
        entry = output[ticker] = {}
        try:
            raw = read_public(f'https://data.sec.gov/submissions/CIK{cik:010}.json',entry)
            j = json.loads(raw)
            f = j['filings']['recent']
            entry.update(identity=int(j['cik'])==cik and ticker in j['tickers'],
                         first=min(f['filingDate']),last=max(f['filingDate']))
            entry['records'],entry['duplicates'] = reduce_rows(f)
            print(ticker,entry['identity'],entry['first'],entry['last'],len(entry['records']),flush=True)
        except (OSError,ValueError,KeyError,TypeError) as e:
            entry.update(error=str(e),status=getattr(e,'code',entry.get('status')))
            print(ticker,e,flush=True)
            if entry['status'] in (401,403,429):
                break
    return output


if __name__ == '__main__':
    with open('sec_facts.json','x') as handle:
        json.dump(collect(),handle,ensure_ascii=False,separators=(',',':'))
