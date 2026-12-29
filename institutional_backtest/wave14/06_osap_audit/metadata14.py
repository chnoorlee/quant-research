"""Only author links, tagged README and Git pointer. No data viewer, /resolve request or redirect."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
from urllib.request import build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

BASE='https://huggingface.co/datasets/OpenSourceAP/CrossSection'
TAG='Data-Release-2026.10'
FILE='Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet'
TARGET='fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58'
URLS={'publisher':'https://www.openassetpricing.com/data/',
      'examples':'https://www.openassetpricing.com/code/',
      'card':f'{BASE}/raw/{TAG}/README.md',
      'pointer':f'{BASE}/raw/{TAG}/{FILE}'}


class Closed(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):
        return None


def pointer(raw):
    match=re.fullmatch(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([a-f0-9]{64})\nsize ([0-9]+)\n?',raw)
    if not match:
        raise ValueError('not a git-lfs pointer')
    return dict(oid=match[1].decode(),size=int(match[2]),matches=match[1].decode()==TARGET and int(match[2])==1439671)


def inspect(kind,raw):
    if kind=='pointer':
        return pointer(raw)
    s=raw.decode('utf-8')
    if kind=='card':
        return dict(cc_by_4=bool(re.search('(?m)^license: *cc-by-4.0 *$',s)),
                    exact_file=FILE in s or FILE.replace('%20',' ') in s,
                    tag=TAG in s,author_credit='Chen' in s and 'Zimmermann' in s,
                    data_license_sentence='data are licensed under' in s.lower())
    return dict(official_link=BASE in s,release='2026.10' in s or 'October 2026' in s,
                limited_history_warning='December 2022' in s)


def probe():
    out={}
    for k,url in URLS.items():
        if k in ('publisher','examples'):
            continue  # Author host declined direct access. No retry.
        record=out[k]=dict(source=url)
        try:
            with build_opener(Closed()).open(url,timeout=15) as f:
                cap=256 if k=='pointer' else 1000000
                record.update(status=f.status,content_type=f.headers.get_content_type(),
                              commit=f.headers.get('X-Repo-Commit'))
                if f.status!=200 or f.headers.get_content_maintype()!='text' or int(f.headers.get('Content-Length','0'))>cap:
                    raise ValueError('unapproved metadata response')
                raw=f.read(cap+1)
                if len(raw)>cap:
                    raise ValueError('unexpected metadata size')
                record.update(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
                record.update(inspect(k,raw))
        except HTTPError as exc:
            record.update(status=exc.code,error='HTTP')
            if exc.code in (401,403,429):
                break
        except Exception as exc:
            record.update(error=type(exc).__name__)
        record['host_utc']=datetime.now(timezone.utc).isoformat()
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--metadata-only',required=True,action='store_true')
    parser.parse_args()
    print(json.dumps(probe(),indent=2))
