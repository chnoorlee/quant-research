import sys
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import time
import urllib.request
import urllib.error
import zipfile

Path(".raw").mkdir(exist_ok=True)
for year in (2014, 2019, 2024):
    quarter = 2 if '--q2' in sys.argv else 1
    name = f'{year}q{quarter}.zip'
    path = Path('.raw') / name
    if path.exists():
        continue
    url = 'https://www.sec.gov/files/dera/data/financial-statement-data-sets/' + name
    record = dict(utc=datetime.now(timezone.utc).isoformat(), url=url)
    try:
        req = urllib.request.Request(url, headers={'User-Agent':'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
        with urllib.request.urlopen(req, timeout=60) as response:
            raw = response.read(150000001)
            record.update(status=response.status, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            if len(raw)<=150000000:
                path.write_bytes(raw)
                record['zip'] = zipfile.is_zipfile(path)
    except urllib.error.HTTPError as e:
        record.update(status=e.code)
    except OSError as e:
        record.update(error=type(e).__name__)
    with open('.raw/replay.jsonl','a') as f:
        print(json.dumps(record), file=f)
    print(record, flush=True)
    if record.get('status') in (401,403,429):
        break
    time.sleep(2)
