"""One GET per public holiday notice. No price feed, retries or redirects."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE/"sources.json").read_bytes())
DOMAINS = {"XSHG":"www.sse.com.cn","XSHE":"www.szse.cn","XBSE":"www.bse.cn"}


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def ranges(body):
    s = re.sub(r"<[^>]+>|\s+|&nbsp;","",body)
    s = re.sub(r"（星期[一二三四五六日]）","",s)
    pairs = re.findall(r"(\d{1,2})月(\d{1,2})日至(\d{1,2})月(\d{1,2})日休市", s)
    if "2025年" not in s or "1月1日休市" not in s or len(pairs) != 5:
        raise ValueError("manual_review")
    return [[1,1,1,1]] + [list(map(int,p)) for p in pairs]


def probe(venue):
    url = SOURCES[venue]["calendar"]
    if not url.startswith("https://"+DOMAINS[venue]+"/"):
        raise ValueError("invalid domain")
    r = {"time_utc":datetime.now(timezone.utc).isoformat(),"url":url}
    try:
        with build_opener(Direct).open(url,timeout=10) as f:
            b = f.read(300001)
            r["http"] = f.status
        if len(b)>300000:
            raise ValueError("size_cap")
        r.update(sha256=hashlib.sha256(b).hexdigest(),size=len(b))
        r["closures"] = ranges(b.decode("utf-8"))
    except Exception as exc:
        r.update(error=type(exc).__name__,status=getattr(exc,"code",None))
    return r


if __name__ == "__main__":
    print(json.dumps({v:probe(v) for v in DOMAINS},indent=2))
