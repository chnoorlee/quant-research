"""One-shot CFTC documentation observations. No background process."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
PREV = ROOT.parents[1]/'wave12/04_us_finra_structure'
sys.path.insert(0,str(PREV))
from schema12 import load
BASE = 'https://www.cftc.gov/MarketReports/CommitmentsofTraders/'
URLS = dict(schedule=BASE+'ReleaseSchedule/index.htm', index=BASE+'HistoricalCompressed/index.htm',
            annual='https://www.cftc.gov/files/dea/history/deacot2027.zip')
LOCAL = ROOT/'.private'
UTC = timezone.utc
BJ = ZoneInfo('Asia/Shanghai')


def now():
    return datetime.now(UTC)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def save(path, obj):
    with path.open('x') as out:
        json.dump(obj,out,indent=2,sort_keys=True)
        out.write('\n')


def request(folder,kind):
    start = now()
    url = URLS[kind]
    try:
        p = subprocess.run(['curl','-q','-sS','--max-time','30','--max-filesize',
            '16000000' if kind=='annual' else '2000000','-w','\n%{http_code}',url],
            capture_output=True,timeout=35)
        raw, sep, code = p.stdout.rpartition(b'\n')
        if not sep:
            raw,code=p.stdout,b'000'
        status,rc=code.decode('ascii'),p.returncode
    except (OSError,subprocess.TimeoutExpired):
        raw,status,rc=b'','000',-1
    received = now()
    receipt=dict(kind=kind,url=url,start=start.isoformat(),received=received.isoformat(),
                 http=status,rc=rc,size=len(raw),sha256=sha(raw))
    with (folder/(kind+'.bin')).open('xb') as out:
        out.write(raw)
    save(folder/(kind+'.json'),receipt)
    if status!='200' or rc:
        raise ValueError('fetch_'+kind+'_'+status)
    return raw

from calendar import month_name
from datetime import date
from html.parser import HTMLParser
import re
from urllib.parse import urljoin


def slots():
    raw = (PREV/'prospective_plan.json').read_bytes()
    if sha(raw)!='0a5ae82e8c447f0f27e97bfb8968d719960d26e4b5a9a77b5240b263c91a14ad':
        raise ValueError('parent plan drift')
    return json.loads(raw)['slots']


def checks():
    out=[]
    for slot in slots():
        t=datetime.fromisoformat(slot['scheduled'])+timedelta(minutes=5)
        end=datetime.fromisoformat(slot['close'])
        out.append(dict(slot=slot['slot'],asof=slot['asof'],utc=t.astimezone(UTC).isoformat(),
                        beijing=t.astimezone(BJ).isoformat(),close_utc=end.astimezone(UTC).isoformat(),
                        holiday_monday=slot['holiday_monday']))
    return out


class Official(HTMLParser):
    def __init__(self,raw):
        super().__init__()
        self.links=[]
        self.rows=[]
        self.text=[]
        self.row=self.cell=None
        self.feed(raw.decode('utf8'))
        self.close()

    def handle_starttag(self,tag,attrs):
        if tag=='a':
            self.links.append(urljoin(URLS['index'],dict(attrs).get('href') or ''))
        if tag=='tr':
            self.row=[]
        if tag=='td':
            self.cell=[]

    def handle_data(self,data):
        self.text.append(data)
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self,tag):
        if tag=='td' and self.row is not None and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell=None
        if tag=='tr' and self.row:
            self.rows.append(self.row)
            self.row=None


def schedule_info(raw):
    page=Official(raw)
    text=' '.join(' '.join(page.text).split())
    if not all(x in text for x in ['3:30 p.m. Eastern time','Wednesday report will include data from the previous Monday']):
        raise ValueError('clock_or_cadence_changed')
    parts=raw.split(b'2027 Release Schedule')
    if len(parts)!=2:
        raise ValueError('year_heading')
    days=[]
    delayed=[]
    for cells in Official(parts[1].split(b'</table>')[0]).rows:
        if cells[0] not in month_name[1:]:
            continue
        for v in filter(None,cells[1:]):
            if not re.fullmatch(r'[0-9]{1,2}\*?',v):
                raise ValueError('day_format')
            d=date(2027,list(month_name).index(cells[0]),int(v.rstrip('*')))
            days.append(d)
            if v.endswith('*'):
                delayed.append(d.isoformat())
    if days!=sorted(set(days)) or not days:
        raise ValueError('date_order')
    weds=[d.isoformat() for d in days if d.weekday()==2]
    expected=[s['scheduled'][:10] for s in slots()]
    return dict(total=len(days),delayed=delayed,wednesdays=len(weds),
                missing=sorted(set(expected)-set(weds)), delayed_wednesdays=sorted(set(weds)&set(delayed)),
                dates_digest=sha(json.dumps([d.isoformat() for d in days]).encode()))


def index_info(raw):
    links=Official(raw).links
    return dict(listed_2026=URLS['annual'].replace('2027','2026') in links,
                listed_2027=links.count(URLS['annual'])==1)


def read(folder,kind):
    meta=json.loads((folder/(kind+'.json')).read_text())
    body=(folder/(kind+'.bin')).read_bytes()
    if (meta['kind']!=kind or meta['url']!=URLS[kind] or meta['size']!=len(body)
            or meta['sha256']!=sha(body) or meta['http']!='200' or meta['rc']):
        raise ValueError('receipt_'+kind)
    return meta,body


def docs(folder):
    a,raw=read(folder,'schedule')
    b,idx=read(folder,'index')
    return dict(schedule=schedule_info(raw),index=index_info(idx),receipts=[a,b],
                actual_publication=None,independent_witness=False,prospective_days=0)


def window(slot,t):
    if t.tzinfo is None:
        raise ValueError('naive_clock')
    if t<datetime.fromisoformat(slot['utc']):
        return 'silent_wait'
    if t>=datetime.fromisoformat(slot['close_utc']):
        return 'missed_window'
    return 'open'


def guard(info,slot):
    calendar=info['schedule']
    baseline=json.loads((ROOT/'initial.json').read_text())
    if (calendar!=baseline['schedule'] or calendar['missing'] or calendar['delayed_wednesdays']):
        raise ValueError('review_schedule_change')
    if not info['index']['listed_2027']:
        raise ValueError('no_official_link')
    prior=None
    for item in info['receipts']:
        a,b=map(datetime.fromisoformat,(item['start'],item['received']))
        if (window(slot,a)!='open' or b.tzinfo is None or a>b or
                b>=datetime.fromisoformat(slot['close_utc']) or (prior is not None and a<prior)):
            raise ValueError('receipt_time')
        prior=b


def replay(folder,slot):
    info=docs(folder)
    meta,raw=read(folder,'annual')
    info['receipts'].append(meta)
    guard(info,slot)
    records=load(raw)
    if max(records).isoformat()!=slot['asof'] or any(d.year!=2027 for d in records):
        raise ValueError('stale_or_future')
    info.update(status='local_only',slot=slot['slot'],asof=slot['asof'],
                row_hashes={d.isoformat():pair[1] for d,pair in records.items()})
    return info


def compare(previous,current):
    if previous['slot']>=current['slot']:
        raise ValueError('sequence')
    return [day for day,h in previous['row_hashes'].items() if current['row_hashes'].get(day)!=h]


def review(number):
    history=[]
    for n in range(1,number+1):
        folder=LOCAL/str(n)
        if not (folder/'result.json').exists():
            raise ValueError('incomplete_slot_'+str(n))
        verified=replay(folder,checks()[n-1])
        if verified!=json.loads((folder/'result.json').read_text()):
            raise ValueError('record_drift')
        if any(compare(prior,verified) for prior in history):
            raise ValueError('version_conflict')
        history.append(verified)
    return dict(status='local_only',verified_files=len(history),independent_witness=False)


def observe(number):
    slot=checks()[number-1]
    state=window(slot,now())
    folder=LOCAL/str(number)
    if state=='silent_wait':
        return state
    if folder.exists():
        if (folder/'failure.json').exists() or not (folder/'result.json').exists():
            return 'blocked_previous_attempt'
        review(number)
        return 'already_attempted'
    folder.mkdir(parents=True,exist_ok=False)
    save(folder/'attempt.json',dict(slot=number,started=now().isoformat(),state=state))
    try:
        if state!='open':
            raise ValueError(state)
        if number>1:
            review(number-1)
        for kind in ('schedule','index','annual'):
            if window(slot,now())!='open':
                raise ValueError('deadline')
            if kind=='annual':
                guard(docs(folder),slot)
            request(folder,kind)
        result=replay(folder,slot)
        save(folder/'result.json',result)
        review(number)
        return 'local_only'
    except Exception as exc:
        safe=str(exc) if type(exc) is ValueError and re.fullmatch('[A-Za-z0-9_]{1,60}',str(exc)) else type(exc).__name__
        save(folder/'failure.json',dict(at=now().isoformat(),reason=safe))
        return 'blocked_'+safe


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    group=cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--plan',action='store_true')
    group.add_argument('--replay-initial',action='store_true')
    group.add_argument('--review',type=int,choices=range(1,53))
    group.add_argument('--observe',type=int,choices=range(1,53))
    args=cli.parse_args()
    if args.plan:
        print(json.dumps(checks(),indent=2))
    elif args.replay_initial:
        if docs(LOCAL/'initial')!=json.loads((ROOT/'initial.json').read_text()):
            raise SystemExit('initial drift')
        print('initial snapshot replay matched')
    elif args.review:
        print(json.dumps(review(args.review)))
    else:
        outcome=observe(args.observe)
        if outcome!='silent_wait':
            print(outcome)
        if outcome.startswith('blocked'):
            raise SystemExit(2)
