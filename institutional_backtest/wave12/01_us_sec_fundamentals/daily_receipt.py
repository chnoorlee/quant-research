"""Offline custody of public SEC daily master index copies. Not a trading calendar."""
from datetime import datetime, timezone
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import re
import sys


def digest(data):
    return sha256(data).hexdigest()


def describe(name,body):
    match=re.fullmatch(r'master\.(\d{8})\.idx',name)
    if not match:
        raise ValueError('expected master.YYYYMMDD.idx')
    dt=datetime.strptime(match[1],'%Y%m%d').date()
    lines=body.decode('latin1').splitlines()
    header='CIK|Company Name|Form Type|Date Filed|Filename'
    start=lines.index(header if header in lines else header.replace('Filename','File Name'))
    count=Counter()
    seen={}
    duplicates=0
    late=0
    for line in lines[start+1:]:
        if not line.strip() or line.startswith('---'):
            continue
        cik,_,form,filed,filename=line.split('|')
        filed_date=datetime.strptime(filed,'%Y%m%d' if len(filed)==8 else '%Y-%m-%d').date()
        if not cik.isdigit() or filed_date>dt or not form or not re.fullmatch(
                r'edgar/data/\d+/\d{10}-\d{2}-\d{6}\.txt',filename):
            raise ValueError('unexpected row')
        key=(cik,filename)
        if key in seen:
            if seen[key]!=line:
                raise ValueError('conflicting row')
            duplicates+=1
            continue
        seen[key]=line
        if filed_date<dt:
            late+=1
        else:
            count[form]+=1
    if not seen:
        raise ValueError('empty index')
    q=(dt.month-1)//3+1
    return dict(day=str(dt),name=name,sha256=digest(body),rows=len(seen),duplicates=duplicates,late_quarantined=late,
                forms={k:count[k] for k in ('10-K','10-K/A','25','25-NSE')},
                expected_url=f'https://www.sec.gov/Archives/edgar/daily-index/{dt.year}/QTR{q}/{name}')


def check(root):
    previous=None
    prior_time=None
    prior_day=''
    for i,folder in enumerate(sorted(root.iterdir()),1):
        if folder.name!=f'{i:08d}' or folder.is_symlink():
            raise ValueError('sequence')
        meta=folder/'receipt.json'
        raw=meta.read_bytes()
        item=json.loads(raw)
        dt=datetime.fromisoformat(item['observed_utc'])
        name=item['index']['name']
        if Path(name).name!=name or dt.tzinfo!=timezone.utc:
            raise ValueError('bad metadata')
        snap=describe(name,(folder/name).read_bytes())
        if (item['previous']!=previous or item['index']!=snap or item['trusted_time'] is not False
                or snap['day']>str(dt.date()) or snap['day']<prior_day
                or (prior_time and dt<=prior_time)):
            raise ValueError('inconsistent history')
        previous=digest(raw)
        prior_day=snap['day']
        prior_time=dt
    return previous,prior_day,prior_time


def append(root,path):
    root.mkdir(mode=0o700,exist_ok=True)
    previous,prior_day,prior_time=check(root)
    body=path.read_bytes()
    snap=describe(path.name,body)
    dt=datetime.now(timezone.utc)
    if snap['day']>str(dt.date()) or snap['day']<prior_day or (prior_time and dt<=prior_time):
        raise ValueError('future date or out-of-order append')
    seq=len(list(root.iterdir()))+1
    folder=root/f'{seq:08d}'
    if previous:
        last=root/f'{seq-1:08d}'/'receipt.json'
        if digest(last.read_bytes())!=previous:
            raise ValueError('concurrent change')
        if json.loads(last.read_bytes())['index']==snap:
            raise ValueError('duplicate receipt')
    folder.mkdir(mode=0o700)
    with (folder/path.name).open('xb') as f:
        f.write(body)
    record=dict(index=snap,previous=previous,observed_utc=dt.isoformat(),trusted_time=False)
    with (folder/'receipt.json').open('x') as f:
        json.dump(record,f,sort_keys=True)
    return check(root)[0]


if __name__=='__main__':
    action,folder,arg=sys.argv[1:]
    if action=='append':
        print(append(Path(folder),Path(arg)))
    elif action=='verify':
        if check(Path(folder))[0]!=arg:
            raise SystemExit('unexpected chain tip')
        print('local integrity only')
    else:
        raise SystemExit('append DIR FILE | verify DIR EXPECTED_TIP')
