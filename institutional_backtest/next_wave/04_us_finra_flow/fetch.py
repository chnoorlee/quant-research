"""Bounded, non-commercial research snapshot. Never commit .private."""
from pathlib import Path
from datetime import datetime, timezone
from hashlib import sha256
import json
import subprocess
import time

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parents[1] / 'sector_data_cache'
PRIVATE = ROOT / '.private'
URL = 'https://cdn.finra.org/equity/regsho/daily/CNMSshvol{}.txt'


def schedule():
    sessions = pd.read_parquet(DATA / 'open.parquet', columns=['SPY']).loc['2019':'2026-01']
    if sessions.SPY.isna().any() or not sessions.index.is_unique or not sessions.index.is_monotonic_increasing:
        raise ValueError('SPY calendar')
    months = sessions.index.to_period('M')
    if not months.unique().equals(pd.period_range('2019-01', '2026-01', freq='M')):
        raise ValueError('missing month')
    if sessions.groupby(months).size().min() < 18:
        raise ValueError('thin calendar')
    return [(g.index[0], g.index[1]) for _, g in sessions.groupby(months)]


def download(key):
    target = PRIVATE / key
    if target.exists():
        return
    p = subprocess.run(['curl', '-sS', '--max-time', '15', '-i', URL.format(key)], capture_output=True)
    headers, _, body = p.stdout.rpartition(b'\r\n\r\n')
    fields = dict(line.lower().split(': ', 1) for line in headers.decode('latin1').splitlines() if ': ' in line)
    code = [line.split()[1] for line in headers.decode('latin1').splitlines() if line.startswith('HTTP/')]
    status = code[-1] if code else 'unknown'
    meta = dict(retrieved=datetime.now(timezone.utc).isoformat(), http=status, curl=p.returncode,
                modified=fields.get('last-modified'), sha256=sha256(body).hexdigest())
    if status == '200' and not p.returncode:
        target.write_bytes(body)
    target.with_suffix('.json').write_text(json.dumps(meta))
    print(key, status, len(body), meta['modified'], flush=True)
    if status in ('403', '429', '401'):
        raise SystemExit('access restricted')
    time.sleep(.35)


if __name__ == '__main__':
    PRIVATE.mkdir(exist_ok=True)
    for date, _ in schedule()[:-1]:
        download(date.strftime('%Y%m%d'))
