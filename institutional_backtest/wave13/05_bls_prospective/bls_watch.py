"""Run in this directory, using a persistent single-writer working copy."""
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'wave12/05_us_macro_energy'))
from audit_bls import extract

PLAN = json.loads((HERE/'preregistration.json').read_text())
ET = ZoneInfo(PLAN['timezone'])
SCHEDULE = 'https://www.bls.gov/schedule/news_release/cpi.htm'
LATEST = 'https://www.bls.gov/news.release/cpi.htm'
DATA = HERE/'.local'
SLOTS = PLAN['slots']


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def now():
    return datetime.now(timezone.utc)


def within(slot,stamp):
    a,b,_ = SLOTS[slot]
    return stamp.tzinfo is not None and a <= stamp.astimezone(ET).isoformat(timespec='minutes')[:16] < b


def get_url(slot):
    return SCHEDULE if SLOTS[slot][2]=='schedule' else LATEST


def save(path,record):
    with path.open('x') as out:
        json.dump(record,out,indent=2)
        out.write('\n')


def capture(slot):
    if slot in ('calendar','baseline'):
        raise ValueError('initial observation budget already consumed')
    DATA.mkdir(exist_ok=True)
    start = now()
    if not within(slot,start):
        raise ValueError('outside registered slot')
    guard(slot)
    folder = DATA/slot
    folder.mkdir()
    meta = dict(slot=slot,url=get_url(slot),start=start.isoformat())
    save(folder/'reserved.json',meta)
    if not within(slot,now()):
        raise ValueError('slot expired')
    result = subprocess.run(['curl','-q','-sS','--max-time','35','--max-filesize','5000000',
                             '-o',str(folder/'body'),'-w','%{http_code}',meta['url']],capture_output=True)
    end = now()
    meta.update(end=end.isoformat(),curl=result.returncode,http=result.stdout.decode())
    if (folder/'body').exists():
        meta['sha256']=sha((folder/'body').read_bytes())
    save(folder/'receipt.json',meta)



def schedule(html,slot):
    records = {}
    for key in (['2026-12','2027-01'] if slot=='calendar' else
                ['2027-01' if slot=='recheck' else '2026-12']):
        label = datetime.strptime(key,'%Y-%m').strftime('%B %Y')
        target = datetime.fromisoformat(PLAN['expected'][key]).replace(hour=8,minute=30,tzinfo=ET)
        cells = re.findall(r'<td>\s*'+label+r'\s*</td>\s*<td>([^<]+)</td>\s*<td>([^<]+)</td>',html,re.I)
        if cells!=[(target.strftime('%b. %d, %Y'), '08:30 AM')]:
            raise ValueError('schedule changed or ambiguous '+key)
        records[key]=target.isoformat()
    return records


def issue(key,html):
    date = datetime.fromisoformat(PLAN['expected'][key])
    # The Wave 12 parser expects a dated archive suffix. On the rolling page
    # this argument is a frozen expected date, never a claimed fetched URL.
    row = extract(key,date.strftime('cpi_%m%d%Y.htm'),html)
    text = ' '.join(html.split())
    found = set(row['prose_values'])
    for verb,amount in re.findall(r'\bthe energy index (declined|fell|decreased|increased|rose) (\d+\.\d) percent over the month\b',text,re.I):
        found.add(int(amount.replace('.',''))*(1 if verb.lower() in ('rose','increased') else -1))
    if found!={row['change_tenths']}:
        raise ValueError('missing or conflicting prose')
    if key=='2026-11' and not re.search(
            r'December 2026 is scheduled to be (?:published|released) on Wednesday, January 13, 2027,? at 8:30 a\.m\. \(ET\)',text):
        raise ValueError('next release notice changed')
    return {k:row[k] for k in ('month','change_tenths','prior_tenths','embargo_utc','reissue')}


def inspect(slot):
    folder = DATA/slot
    if not folder.exists():
        return {'status':'NO_RECORD'}
    if not (folder/'receipt.json').exists():
        return {'status':'INTERRUPTED'}
    meta = json.loads((folder/'receipt.json').read_text())
    if meta.get('http') in ('401','403','429','451'):
        return dict(meta,status='DENIED')
    if meta.get('http')!='200' or meta.get('curl')!=0:
        return dict(meta,status='FAILED_HTTP')
    raw = (folder/'body').read_bytes()
    start,end = [datetime.fromisoformat(meta[k]) for k in ('start','end')]
    if (meta['slot']!=slot or meta['url']!=get_url(slot) or sha(raw)!=meta['sha256']
            or not within(slot,start) or not within(slot,end) or end<start):
        return dict(meta,status='INVALID_RECEIPT')
    html = raw.decode(errors='replace')
    key = SLOTS[slot][2]
    try:
        facts = schedule(html,slot) if key=='schedule' else issue(key,html)
    except ValueError as exc:
        return dict(meta,status='REVIEW',reason=str(exc))
    return dict(meta,status='OBSERVED',facts=facts)


def guard(slot):
    frozen = json.loads((HERE/'baseline.json').read_text())['slots']
    for key in ('calendar','baseline'):
        if inspect(key)!=frozen[key]:
            raise ValueError('original observation state missing or changed')
    if any(inspect(k)['status'] in ('DENIED','INTERRUPTED','INVALID_RECEIPT') for k in SLOTS):
        raise ValueError('stop after denial, interruption or integrity failure')
    if slot in ('check','recheck'):
        return
    required = 'recheck' if slot=='revision' else 'check'
    if inspect(required)['status']!='OBSERVED':
        raise ValueError('missing or changed prior-day schedule')


def compare(records):
    result = {}
    first = records['first']
    if first['status']!='OBSERVED':
        return {'status':'NO_FIRST_SLOT'}
    old = first['facts']['change_tenths']
    for name in ('second','third','review','revision'):
        rec = records[name]
        if rec['status']!='OBSERVED':
            continue
        new = rec['facts']['prior_tenths' if name=='revision' else 'change_tenths']
        result[name] = dict(delta_tenths=new-old, threshold_flip=(old>0)!=(new>0),
                            bytes_differ=first['sha256']!=rec['sha256'])
    return {'status':'PUBLIC_COMPARISON_ONLY','pairs':result}


def report():
    records = {k:inspect(k) for k in SLOTS}
    return dict(slots=records,comparison=compare(records),independent_witness=False,
                first_publication_verified=False,performance_allowed=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['report',*SLOTS])
    args = parser.parse_args()
    if args.action!='report':
        capture(args.action)
    audit = report()
    print(json.dumps(audit,indent=2))
    if args.action!='report' and audit['slots'][args.action]['status']!='OBSERVED':
        raise SystemExit(2)
