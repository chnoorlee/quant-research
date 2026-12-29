"""One pass, serial, no retry after denial."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import urllib.request

ROOT = Path('.local')
QUARTERS = ('2025q1','2025q2','2025q3','2025q4','2026q1')
LOG = ROOT/'fetch.json'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fetch(items):
    ROOT.mkdir(exist_ok=True)
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    for name, url in items:
        if name in log:
            continue
        time.sleep(1)
        p = ROOT/name
        record = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
        try:
            req = urllib.request.Request(url, headers={'User-Agent':
                'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
            with urllib.request.urlopen(req, timeout=45) as response:
                data = response.read(30000001)
            if len(data)>30000000:
                raise ValueError('size cap')
            p.write_bytes(data)
            record.update(sha256=digest(p), size=len(data))
        except Exception as e:
            record['error'] = str(e)
        log[name] = record
        LOG.write_text(json.dumps(log, indent=2))
        print(name, record, flush=True)
        if 'error' in record:
            raise SystemExit('acquisition stopped')


if __name__ == '__main__':
    fetch((q+'.zip','https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/'+q+'_form345.zip') for q in QUARTERS)
    fetch((c+'.json','https://data.sec.gov/submissions/CIK'+c.zfill(10)+'.json')
          for c in ('2488','19617','21344'))
    # Round C: bounded SEC filings index repair, same issuer and dates.
    import re
    files = json.loads((ROOT/'19617.json').read_text())['filings']['files']
    names = [f['name'] for f in files if f['filingFrom'] <= '2025-12-31'
             and f['filingTo'] >= '2025-01-01']
    if len(names)>18 or any(not re.fullmatch(r'CIK0000019617-submissions-[0-9]{3}\.json',n) for n in names):
        raise ValueError('unexpected archive')
    fetch((n,'https://data.sec.gov/submissions/'+n) for n in names)
