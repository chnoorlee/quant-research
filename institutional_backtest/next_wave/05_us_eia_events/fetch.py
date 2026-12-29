"""Bounded archive retrieval, never downloads prices."""
import hashlib
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = 'https://www.eia.gov/petroleum/supply/weekly/archive/'
CACHE = Path('.venv/wpsr')


def download(item):
    key, url = item
    dest = CACHE / key
    meta = CACHE / (key + '.json')
    if meta.exists():
        info = json.loads(meta.read_text())
        if info['url'] != url or info['sha256'] != hashlib.sha256(dest.read_bytes()).hexdigest():
            raise ValueError(key)
        return info
    result = subprocess.run(['curl', '-fsS', '--max-time', '50', url], capture_output=True)
    data = result.stdout
    info = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
    if result.returncode or (key != 'index' and not data.startswith(b'%PDF')):
        return dict(info, error=result.stderr.decode()[:140] or 'invalid response')
    dest.write_bytes(data)
    info['sha256'] = hashlib.sha256(data).hexdigest()
    meta.write_text(json.dumps(info))
    return info


if __name__ == '__main__':
    CACHE.mkdir(exist_ok=True)
    index = download(('index', ROOT))
    if 'error' in index:
        raise RuntimeError(index)
    dates = sorted(set(re.findall(r'/2024/(2024_0[123]_\d\d)/wpsr_', (CACHE/'index').read_text(errors='ignore'))))
    if len(dates) != 13:
        raise ValueError(dates)
    urls = {d: ROOT + '2024/' + d + '/pdf/wpsrall.pdf' for d in dates}
    with ThreadPoolExecutor(3) as pool:
        sources = dict(zip(dates, pool.map(download, urls.items())))
    target = Path('sources.json')
    if target.exists():
        pinned = json.loads(target.read_text())
        for k in dates:
            if sources[k].get('sha256') != pinned[k]['sha256']:
                raise ValueError(('archive drift or missing', k, sources[k]))
        # Archive index grows over time. Preserve the original retrieval metadata.
        print('Verified all 13 issue hashes')
    else:
        target.write_text(json.dumps(dict(index=index, **sources), indent=2)+'\n')
    print({k:v['error'] for k,v in sources.items() if 'error' in v})
