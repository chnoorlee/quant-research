"""Validate one official Legacy futures-only archive. No return series or signals exported."""
import csv
import io
import json
import re
import zipfile
from collections import Counter
from datetime import date
from decimal import Decimal

from capture12 import CACHE, URL, sha

CODE = '13874A'
MARKET = 'E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE'
NAMES = {
    0: 'Market and Exchange Names',
    1: 'As of Date in Form YYMMDD',
    2: 'As of Date in Form YYYY-MM-DD',
    3: 'CFTC Contract Market Code',
    4: 'CFTC Market Code in Initials',
    7: 'Open Interest (All)',
    101: 'Concentration-Gross LT = 4 TDR-Long (All)',
    102: 'Concentration-Gross LT =4 TDR-Short (All)',
    103: 'Concentration-Gross LT =8 TDR-Long (All)',
    104: 'Concentration-Gross LT =8 TDR-Short (All)',
    126: 'CFTC Contract Market Code (Quotes)'
}


def validate(row):
    if len(row) != 129 or row[0].strip() != MARKET or row[4].strip() != 'CME':
        raise ValueError('market')
    if row[3].strip() != CODE or row[126].strip() != CODE:
        raise ValueError('code')
    day = date.fromisoformat(row[2].strip())
    if day.strftime('%y%m%d') != row[1].strip():
        raise ValueError('date')
    if not re.fullmatch('[1-9][0-9]*',row[7].strip()):
        raise ValueError('open interest')
    raw = [n.strip() for n in row[101:105]]
    if not all(re.fullmatch(r'[0-9]{1,3}(?:\.[0-9])?', n) for n in raw):
        raise ValueError('precision')
    long4, short4, long8, short8 = map(Decimal,raw)
    if not (0 <= long4 <= long8 <= 100 and 0 <= short4 <= short8 <= 100):
        raise ValueError('bounds')
    return day, long4-short4


def check_rows(reader):
    header = next(reader,[])
    if len(header)!=129 or len(set(header))!=129 or any(header[k]!=v for k,v in NAMES.items()):
        raise ValueError('header drift')
    seen = {}
    for row in reader:
        if len(row)!=129:
            raise ValueError('layout')
        if CODE not in (row[3].strip(),row[126].strip()) and row[0].strip()!=MARKET:
            continue
        day, spread = validate(row)
        if day in seen:
            raise ValueError('duplicate')
        # Keep a fingerprint of the complete parsed row, including components
        # which could be revised equally and leave the spread unchanged.
        seen[day] = (spread, sha(json.dumps(row,separators=(',',':')).encode('ascii')))
    if not seen:
        raise ValueError('missing')
    return seen


def load(raw):
    if len(raw)>16000000:
        raise ValueError('archive size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=['annual.txt'] or z.getinfo('annual.txt').file_size>40000000:
            raise ValueError('unexpected archive')
        entry = z.getinfo('annual.txt')
        if entry.compress_type not in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED) or entry.flag_bits & 1:
            raise ValueError('compression or encryption')
        with z.open('annual.txt') as f:
            return check_rows(csv.reader(io.TextIOWrapper(f,encoding='latin1',newline=''),strict=True))


def scan():
    meta = json.loads((CACHE/'receipt.json').read_text())
    raw = (CACHE/'archive.bin').read_bytes()
    if (meta['url']!=URL or meta['http']!='200' or meta['curl'] or
            meta['size']!=len(raw) or meta['sha256']!=sha(raw)):
        raise ValueError('fetch integrity')
    seen = sorted(load(raw))
    if any(day.year!=2026 for day in seen):
        raise ValueError('archive year')
    return dict(receipt=meta, code=CODE, verified_rows=len(seen),
                first=seen[0].isoformat(), last=seen[-1].isoformat(),
                december_dates=[d.isoformat() for d in seen if d.month==12],
                weekdays=dict(Counter(d.isoweekday() for d in seen)),
                anchored_original_releases=0, usage='schema_only', performance=None)


if __name__=='__main__':
    print(json.dumps(scan(),indent=2))
