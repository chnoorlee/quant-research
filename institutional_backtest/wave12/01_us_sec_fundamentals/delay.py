"""Public archive diagnostics, no price or order functionality."""
import json
import re
import sys
from collections import defaultdict,Counter
from datetime import date,datetime,timezone
from hashlib import sha256
from pathlib import Path
from statistics import median
from zipfile import ZipFile
from zoneinfo import ZoneInfo

OLD = {320193,789019,1018724,1652044,1326801,1045810,1318605,1067983,
       19617,1403161,1141391,731766,34088,200406,80424,354950,909832,
       1551152,70858,21344,77476,310158,1730168,104169,1108524,858877,
       1341439,796343,1065280,2488}
CLOSE = {2017:date(2017,10,2),2022:date(2022,10,3)}


def day(s):
    return datetime.strptime(s,'%Y%m%d').date()


def release(row):
    dt = datetime.fromisoformat(row['accepted'])
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo('America/New_York'))
    return max(day(row['filed']),dt.astimezone(timezone.utc).date())


def archive(path):
    result = defaultdict(list)
    with ZipFile(path) as z, z.open('sub.txt') as f:
        header = f.readline().decode().split()
        for line in f:
            r = dict(zip(header,line.decode('latin1').rstrip('\r\n').split('\t'),strict=True))
            if r['form'] in ('10-K','10-K/A'):
                result[int(r['cik'])].append(r)
    return result


def select(rows,year,cut):
    period = f'{year}0630'
    known = [r for r in rows if r['period']==period and release(r)<cut]
    if any(r['form']=='10-K/A' for r in known):
        return 'amended',None
    annual = [r for r in known if r['form']=='10-K' and r['fp']=='FY']
    if len(annual)!=1:
        return 'missing' if not annual else 'duplicate',None
    r = annual[0]
    if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',r['adsh']) or day(r['filed'])<day(period):
        return 'invalid',None
    return 'ok',r


def read_index(path):
    header=False
    with path.open(encoding='latin1') as f:
        for line in f:
            if not header:
                header=line.replace('File Name','Filename').startswith('CIK|Company Name|Form Type|Date Filed|Filename')
                continue
            if not line.strip() or line.startswith('---'):
                continue
            cik,_,form,stamp,name=line.rstrip().split('|')
            if form not in ('10-K','10-K/A','25','25-NSE'):
                continue
            acc=Path(name).stem
            if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',acc):
                raise ValueError('index accession')
            yield int(cik),form,(day(stamp) if len(stamp)==8 else date.fromisoformat(stamp)),acc
    if not header:
        raise ValueError('missing SEC index header')


def index_check(events,prior,current,cut):
    for row in (prior,current):
        e=('10-K',day(row['filed']),row['adsh'])
        if events.count(e)!=1:
            return 'index_mismatch'
    if any(kind=='10-K/A' and day(prior['filed'])<=dt<cut for kind,dt,_ in events):
        return 'index_amendment'
    return 'ok'


def cohort(y,prev,cur,index=None):
    ids = {k for k,rs in cur.items() if any(r['form']=='10-K' and r['fp']=='FY'
        and r['period']==f'{y}0630' for r in rs)}
    scores = {}
    missing = set()
    rejected = Counter()
    for k in sorted(ids-OLD):
        for t,rows in [(y,cur),(y-1,prev)]:
            reason,r = select(rows.get(k,[]),t,CLOSE[y])
            if reason!='ok':
                if t==y-1 and reason=='missing':
                    missing.add(k)
                rejected[f'{t}_{reason}']+=1
                break
            lag = (release(r)-day(r['period'])).days
            if t==y:
                current = lag
                current_row = r
            else:
                if index is not None:
                    reason=index_check(index.get(k,[]),r,current_row,CLOSE[y])
                    if reason!='ok':
                        rejected[reason]+=1
                        break
                scores[k]=lag-current
    n = len(ids-OLD)
    audit = {}
    if index is not None:
        def has(k,forms,year,q):
            return any(kind in forms and dt.year==year and (dt.month-1)//3+1==q
                       for kind,dt,_ in index.get(k,[]))
        audit['missing_prior_with_q3_10k']=sum(has(k,{'10-K'},y-1,3) for k in missing)
        audit['missing_prior_with_q4_10k']=sum(has(k,{'10-K'},y-1,4) for k in missing)
        for q in (3,4):
            flags={k for k in index if has(k,{'25','25-NSE'},y,q)}
            audit[f'q{q}_form25_ciks']=len(flags)
            audit[f'q{q}_form25_current']=len(flags & (ids-OLD))
            audit[f'q{q}_form25_paired']=len(flags & scores.keys())
            audit[f'q{q}_all_index_10k_ciks']=sum(has(k,{'10-K'},y,q) for k in index)
        audit['current_original_verified']=sum(
            index.get(k,[]).count(('10-K',day(r['filed']),r['adsh']))==1
            for k in ids-OLD for r in cur[k] if r['form']=='10-K' and
            r['period']==f'{y}0630' and r['fp']=='FY')
    return dict(**audit,year=y,total=len(ids),excluded=len(ids&OLD),denominator=n,
                paired=len(scores),coverage=len(scores)/n if n else None,
                numerical_gate=len(scores)>=100 and len(scores)*5>=4*n,
                rejects=dict(rejected),faster=sum(x>0 for x in scores.values()),
                unchanged=sum(x==0 for x in scores.values()),
                slower=sum(x<0 for x in scores.values()),
                median_change_days=median(scores.values()) if scores else None)


def verify(root):
    ok = {}
    for line in Path('sources.jsonl').read_text().splitlines():
        r=json.loads(line)
        if r.get('status')==200:
            p=root/('extra' if r.get('supplement') else '.')/r['name']
            if sha256(p.read_bytes()).hexdigest()!=r['sha256']:
                raise ValueError('source changed')
            ok[r['name']]=p
    return ok


def main(root):
    paths=verify(root)
    out=[]
    for y in CLOSE:
        if not all(f'{t}q3.zip' in paths for t in [y-1,y]):
            out.append(dict(year=y,blocked='missing archive'))
            continue
        index=defaultdict(list)
        for t,q in ((y-1,3),(y-1,4),(y,1),(y,2),(y,3),(y,4)):
            path=paths.get(f'{t}q{q}.idx')
            if path is None:
                break
            for k,form,dt,acc in read_index(path):
                index[k].append((form,dt,acc))
        else:
            out.append(cohort(y,archive(paths[f'{y-1}q3.zip']),archive(paths[f'{y}q3.zip']),index))
            continue
        out.append(dict(year=y,blocked='incomplete index chain'))
    return dict(cohorts=out,returns=None,blocked=True,prospective_days=0)


if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1])),indent=2))
