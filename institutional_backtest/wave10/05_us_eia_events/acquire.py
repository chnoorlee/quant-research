"""Bounded EIA acquisition. No price source."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

CACHE = Path('.cache')
LATEST = 'https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W'
ROOT = 'https://www.eia.gov/petroleum/supply/weekly/archive/'
LOG = Path('sources.json')


def fetch(pair):
    name, url = pair
    dest = CACHE/name
    result = subprocess.run(['curl','-fsS','--max-time','55',url], capture_output=True)
    record = dict(url=url, retrieved=datetime.now(timezone.utc).isoformat())
    if result.returncode or (name not in ('index','latest') and not result.stdout.startswith(b'%PDF')):
        return dict(record,error=result.stderr.decode()[:120] or 'bad PDF')
    dest.write_bytes(result.stdout)
    return dict(record, sha256=hashlib.sha256(result.stdout).hexdigest())


def keys(index):
    return sorted(set(re.findall(r'/2025/(2025_\d\d_\d\d)/wpsr_', index.read_text(errors='ignore'))))


if __name__=='__main__':
    CACHE.mkdir(exist_ok=True)
    if LOG.exists():
        records = json.loads(LOG.read_text())
        jobs = [(k,v['url']) for k,v in records.items() if 'sha256' in v and not (CACHE/k).exists()]
        with ThreadPoolExecutor(3) as pool:
            for (k,_), rec in zip(jobs,pool.map(fetch,jobs)):
                if k not in ('index','latest') and rec.get('sha256')!=records[k]['sha256']:
                    raise ValueError((k,rec))
    else:
        records = {'index':fetch(('index',ROOT))}
        if 'error' in records['index']:
            raise RuntimeError(records)
        dates = keys(CACHE/'index')
        print(len(dates),dates,flush=True)
        if not 50<=len(dates)<=54:
            raise ValueError('index')
        jobs = [(d,ROOT+'2025/'+d+'/pdf/wpsrall.pdf') for d in dates]
        with ThreadPoolExecutor(3) as pool:
            records.update(zip(dates,pool.map(fetch,jobs)))
        records['latest']=fetch(('latest',LATEST))
        LOG.write_text(json.dumps(records,indent=2)+'\n')
        print({k:v for k,v in records.items() if 'error' in v})
