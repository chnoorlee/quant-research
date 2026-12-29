"""Opt-in public Treasury probe. No redirects, API, local PDF persistence or retries."""
import datetime as dt
import hashlib
import json
import subprocess
import urllib.request
import urllib.error

DATES = ('20240102','20240108','20240116','20240122')
BASE = 'https://www.treasurydirect.gov/instit/annceresult/press/preanre/2024/R_{}_{}.pdf'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def fetch(day):
    if day not in DATES:
        raise ValueError('not registered')
    out = {'url': BASE.format(day,1 if day==DATES[0] else 2)}
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(out['url'],timeout=15) as f:
        blob = f.read(1_000_001)
        if f.status != 200 or len(blob)>1_000_000 or not blob.startswith(b'%PDF'):
            raise ValueError('invalid document')
        out.update(observed_host_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                   sha256=hashlib.sha256(blob).hexdigest(),size=len(blob),status=f.status,
                   modified=f.headers.get('Last-Modified'))
    text = subprocess.run(['pdftotext','-layout','-','-'],input=blob,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,check=True,timeout=10).stdout.decode()
    return out,text


def parse(text):
    import re
    def field(pat):
        found = re.findall(r'^[ \t]*'+pat+r'[ \t]*$',text,re.M)
        if len(found)!=1:
            raise ValueError('missing or duplicated field: '+pat)
        return found[0]

    def date(label):
        v = field(label+r'([A-Z][a-z]+ [0-9]{1,2}, 2024)'+('.*' if label=='' else ''))
        return dt.datetime.strptime(v,'%B %d, %Y').date().isoformat()

    field(r'TREASURY AUCTION RESULTS')
    field(r'Term and Type of Security +91-Day Bill')
    return dict(auction=date(''), issue=date('Issue Date +'), maturity=date('Maturity Date +'),
                security=field(r'CUSIP Number +([0-9A-Z]{9})'),
                discount_pct=field(r'High Rate(?: +1)? +([0-9]+[.][0-9]{3})%'),
                price=field(r'Price +([0-9]+[.][0-9]{6})'))


def collect():
    rows=[]
    for day in DATES:
        try:
            info,txt=fetch(day)
        except urllib.error.HTTPError as exc:
            rows.append(dict(day=day,error='http',status=exc.code))
            if exc.code in (401,403,429):
                break
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            rows.append(dict(day=day,error=type(exc).__name__))
        else:
            try:
                info['facts']=parse(txt)
            except ValueError as exc:
                info['error']=str(exc)
            rows.append(info)
    return rows


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--fetch-public',action='store_true',required=True)
    parser.parse_args()
    result=collect()
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if len(result)==4 and all('facts' in r for r in result) else 2)
