"""Download only two public quarter ZIPs, one request per file."""
from pathlib import Path
import hashlib
import json
from datetime import datetime, timezone
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CACHE = ROOT/'.local'
NAMES = ('2026q2_form345.zip','2026q3_form345.zip')
URL = 'https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fetch():
    CACHE.mkdir(exist_ok=True)
    for name in NAMES:
        out = CACHE/name
        if out.exists():
            continue
        time.sleep(2)
        rec = {'url':URL+name,'utc':datetime.now(timezone.utc).isoformat()}
        try:
            req = Request(URL+name,headers={'User-Agent':
                'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
            with urlopen(req,timeout=40) as res:
                raw = res.read(25000001)
            if len(raw)>25000000 or not raw.startswith(b'PK'):
                raise ValueError('unexpected content')
            with out.open('xb') as f:
                f.write(raw)
            rec.update(bytes=len(raw),sha256=sha(out))
        except Exception as e:
            rec['failure'] = type(e).__name__ + ' ' + str(e)
            raise
        finally:
            with (CACHE/'requests.jsonl').open('a') as log:
                print(json.dumps(rec),file=log)
            print(rec,flush=True)


if __name__=='__main__':
    fetch()
