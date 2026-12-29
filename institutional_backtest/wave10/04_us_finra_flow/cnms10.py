"""Bounded FINRA public file collector. Only receipts and aggregates leave .private."""
import argparse
import re
from fractions import Fraction
import json
import subprocess
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parents[1] / 'next_wave/04_us_finra_flow'
SPEC = json.loads((ROOT/'preregistration.json').read_text())
DATES = SPEC['monthly'] + SPEC['controls']
PRIVATE = ROOT/'.private'
URL = 'https://cdn.finra.org/equity/regsho/daily/CNMSshvol{}.txt'
ET = ZoneInfo('America/New_York')


def stamp(day, hour=16, minute=0):
    return datetime.strptime(day,'%Y%m%d').replace(hour=hour,minute=minute,tzinfo=ET)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(raw, day):
    lines = raw.decode('ascii').splitlines()
    if (len(lines)<2 or lines[0] != 'Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market'
            or str(len(lines)-2) != lines[-1]):
        raise ValueError('layout')
    scores = {}
    for row in lines[1:-1]:
        d, name, s, e, v, venue = row.split('|')
        if d != day:
            raise ValueError('day')
        if name not in SPEC['universe']:
            continue
        if name in scores or not venue.strip() or not all(re.fullmatch(r'[0-9]{1,18}(?:\.[0-9]{1,6})?',x) for x in (s,e,v)):
            raise ValueError('row')
        s,e,v = map(Fraction,(s,e,v))
        if not (0 <= e <= s <= v and v>0):
            raise ValueError('volume')
        scores[name] = s/v
    if set(scores) != set(SPEC['universe']):
        raise ValueError('coverage')
    return sorted(scores, key=lambda x:(-scores[x],x))[:3]


def capture(day):
    start = datetime.now(timezone.utc)
    if start <= stamp(day):
        raise ValueError('session not closed')
    p = subprocess.run(['curl','-sS','--max-time','18','--max-filesize','2000000',
                        '-w','\n%{http_code}\n%header{last-modified}',URL.format(day)],
                       capture_output=True)
    end = datetime.now(timezone.utc)
    body, code, modified = p.stdout.rsplit(b'\n',2)
    receipt = dict(day=day,start=start.isoformat(),received=end.isoformat(),
                   http=code.decode(),curl=p.returncode,mtime_diagnostic=modified.decode(),
                   sha256=digest(body),size=len(body),quality='http_error')
    if code == b'200' and not p.returncode:
        try:
            verify(body,day)
            receipt['quality'] = 'complete'
        except ValueError:
            receipt['quality'] = 'invalid'
    PRIVATE.mkdir(exist_ok=True)
    path = PRIVATE / end.strftime('%Y%m%dT%H%M%S%f')
    with path.with_suffix('.bin').open('xb') as f:
        f.write(body)
    with path.with_suffix('.json').open('x') as f:
        json.dump(receipt,f)
    print(day,receipt['http'],receipt['quality'],flush=True)
    if code in (b'401',b'403',b'429'):
        raise SystemExit('access restricted')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('day',choices=['initial']+[r[0] for r in DATES])
    args = parser.parse_args()
    for day in ([x[0] for x in DATES[:5]] if args.day=='initial' else [args.day]):
        capture(day)
