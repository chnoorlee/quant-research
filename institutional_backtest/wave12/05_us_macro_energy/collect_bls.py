"""Bounded serial public BLS archive retrieval. Stops on access denial."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import subprocess
import time

CACHE = Path('.cache')
BASE = 'https://www.bls.gov'
INDEX = BASE+'/bls/news-release/cpi.htm'
LOG = Path('sources.json')
MONTHS = [f'{y}-{m:02d}' for y in range(2019,2025) for m in range(1,13)]


def entries(html):
    found = {}
    for path, label in re.findall(r'href="(/news.release/archives/cpi_\d{8}\.htm)">([A-Za-z]+ 20\d\d) Consumer Price Index',html):
        key = datetime.strptime(label,'%B %Y').strftime('%Y-%m')
        if key in MONTHS:
            if key in found:
                raise ValueError('duplicate '+key)
            found[key] = BASE+path
    if sorted(found)!=MONTHS or len(set(found.values()))!=72:
        raise ValueError(('index incomplete',sorted(set(MONTHS)-set(found))))
    return found


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def obtain(key,url):
    path = CACHE/key
    if not path.exists():
        res = subprocess.run(['curl','-q','-sS','--max-time','30','-w','%{http_code}',url,'-o',str(path)+'.part'],capture_output=True)
        if res.returncode or res.stdout!=b'200':
            return dict(url=url,http=res.stdout.decode(),curl=res.returncode,
                        utc=datetime.now(timezone.utc).isoformat(),error='fetch')
        Path(str(path)+'.part').rename(path)
        time.sleep(1)
    return dict(url=url,sha256=digest(path),utc=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat())


def main():
    CACHE.mkdir(exist_ok=True)
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    def get(k,url):
        if k in log and 'error' in log[k]:
            raise ValueError(log[k])
        rec = obtain(k,url)
        if k in log:
            if log[k]['url']!=url or (k!='index' and log[k]['sha256']!=rec.get('sha256')):
                raise ValueError(('source drift',k))
        else:
            log[k] = rec
            LOG.write_text(json.dumps(log,indent=2)+'\n')
        if rec.get('http') in ('401','403','429') or k=='index' and 'error' in rec:
            raise RuntimeError(rec)
    get('index',INDEX)
    urls = entries((CACHE/'index').read_text(errors='replace'))
    for k in MONTHS:
        get(k,urls[k])
    print('sources',len(log))


if __name__=='__main__':
    main()
