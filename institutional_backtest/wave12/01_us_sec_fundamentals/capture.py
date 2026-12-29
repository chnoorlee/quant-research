"""Retrieve fixed public static files serially, once per fresh directory."""
from pathlib import Path
import urllib.request
import urllib.error
from datetime import datetime,timezone
import json
import time
from hashlib import sha256
import sys

BASE = 'https://www.sec.gov/'
SOURCES = {f'{y}q3.zip': BASE+f'files/dera/data/financial-statement-data-sets/{y}q3.zip'
           for y in [2016,2017,2021,2022]}
SOURCES.update({f'{y}q{q}.idx':BASE+f'Archives/edgar/full-index/{y}/QTR{q}/master.idx'
                for y in (2017,2022) for q in (3,4)})
EXTRA = {f'{y}q{q}.idx':BASE+f'Archives/edgar/full-index/{y}/QTR{q}/master.idx'
         for base in (2017,2022) for y,q in ((base-1,3),(base-1,4),(base,1),(base,2))}


def capture(root,sources):
    root.mkdir(mode=0o700,exist_ok=False)
    for name,url in sources.items():
        record = dict(name=name,url=url,start=datetime.now(timezone.utc).isoformat())
        req = urllib.request.Request(url,headers={'User-Agent':'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
        try:
            with urllib.request.urlopen(req,timeout=70) as f:
                body = f.read(160000001)
                record.update(status=f.status,sha256=sha256(body).hexdigest(),size=len(body),
                              modified=f.headers.get('Last-Modified'))
                if len(body)<=160000000 and f.status==200:
                    (root/name).write_bytes(body)
        except urllib.error.HTTPError as ex:
            record['status']=ex.code
        except OSError as ex:
            record['error']=type(ex).__name__
        record['end']=datetime.now(timezone.utc).isoformat()
        with (root/'sources.jsonl').open('a') as log:
            print(json.dumps(record),file=log)
        print(record,flush=True)
        if record.get('status') in (401,403,429):
            break
        time.sleep(3)


if __name__=='__main__':
    capture(Path(sys.argv[1]),EXTRA if '--extra' in sys.argv else SOURCES)
