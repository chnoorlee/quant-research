"""Check whether the default-branch publisher license is expressly tied to the same file."""
from metadata14 import BASE,FILE,Closed,inspect
from urllib.request import build_opener
from urllib.error import HTTPError
from datetime import datetime,timezone
import argparse
import json
import hashlib


def verify():
    rows={}
    for k,name in [('card','README.md'),('pointer',FILE)]:
        url=f'{BASE}/raw/main/{name}'
        rec=rows[k]=dict(source=url,host_utc=datetime.now(timezone.utc).isoformat())
        try:
            with build_opener(Closed()).open(url,timeout=40) as f:
                cap=256 if k=='pointer' else 100000
                rec.update(status=f.status,commit=f.headers.get('X-Repo-Commit'))
                if f.status!=200 or f.headers.get_content_maintype()!='text' or int(f.headers.get('Content-Length','0'))>cap:
                    raise ValueError('metadata only')
                raw=f.read(cap+1)
                if len(raw)>cap:
                    raise ValueError('oversize')
                rec.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
                rec.update(inspect(k,raw))
                if k=='card':
                    rec.update(license_link=b'creativecommons.org/licenses/by/4.0' in raw,
                               explicit_release=b'2026.10' in raw,
                               publication=b'Chen and Zimmermann (2022)' in raw)
        except HTTPError as exc:
            rec.update(status=exc.code,error='HTTP')
            break
        except Exception as exc:
            rec.update(error=type(exc).__name__)
            break
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--metadata-only',action='store_true',required=True)
    parser.parse_args()
    print(json.dumps(verify(),indent=2))
