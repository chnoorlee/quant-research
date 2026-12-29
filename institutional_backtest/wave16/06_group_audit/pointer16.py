"""Fixed metadata URLs only. No redirect, viewer, object or credential input."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler

ROOT = 'https://huggingface.co/datasets/OpenSourceAP/CrossSection/raw/'
PATH = 'Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet'
URLS = {'tag_pointer':'Data-Release-2026.10/'+PATH,
        'tag_card':'Data-Release-2026.10/README.md',
        'main_card':'main/README.md', 'main_pointer':'main/'+PATH}


class Closed(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def parse_pointer(raw):
    m = re.fullmatch(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([a-f0-9]{64})\nsize (\d+)\n',raw)
    if not m:
        raise ValueError('unexpected pointer')
    return dict(oid=m[1].decode(), size=int(m[2]))


def inspect(key):
    url = ROOT+URLS[key]
    info = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
    try:
        with build_opener(Closed()).open(url, timeout=12) as f:
            info.update(status=f.status, commit=f.headers.get('X-Repo-Commit'))
            ptr = key.endswith('pointer')
            if f.status != 200 or f.url != url or f.headers.get_content_type() != 'text/plain':
                raise ValueError('transport')
            if ptr and f.headers.get('Content-Length') not in (None,'132'):
                raise ValueError('pointer length')
            raw = f.read(133 if ptr else 60001)
            if ptr:
                info.update(parse_pointer(raw))
            else:
                if len(raw)>60000:
                    raise ValueError('size')
                s = raw.decode().lower()
                info.update(cc='license: cc-by-4.0' in s, tag='2026.10' in s,
                            exact='predictorlsretwide.parquet' in s,
                            cc_link='creativecommons.org/licenses/by/4.0' in s)
            info.update(sha256=sha256(raw).hexdigest(), length=len(raw))
    except HTTPError as e:
        info.update(status=e.code)
    except Exception as e:
        info.update(error=type(e).__name__)
    return info


if __name__ == '__main__':
    print(json.dumps({k:inspect(k) for k in URLS},indent=2))
