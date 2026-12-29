"""Frozen coverage audit, standard library only. Never estimates returns."""
from collections import defaultdict, Counter
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo
from pathlib import Path
import json
import hashlib
import zipfile

# Frozen config order. Deliberately no current ticker join.
OLD = [320193,789019,1018724,1652044,1326801,1045810,1318605,1067983,
       19617,1403161,1141391,731766,34088,200406,80424,354950,909832,
       1551152,70858,21344,77476,310158,1730168,104169,1108524,858877,
       1341439,796343,1065280,2488]
TAGS = (b'NetCashProvidedByUsedInOperatingActivities', b'NetIncomeLoss', b'Assets')
CLOSE = {2014:'2014-06-30',2019:'2019-06-28',2024:'2024-06-28'}


def day(s):
    return datetime.strptime(s,'%Y%m%d').date()


def visible(row):
    dt = datetime.fromisoformat(row['accepted'])
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo('America/New_York'))
    return max(day(row['filed']), dt.astimezone(timezone.utc).date())


def select(rows, close, quarantine):
    # Restrict to visible rows before ordering. No future amendment veto.
    known = [r for r in rows if visible(r) < close and
             0 <= (close-day(r['period'])).days <= 550]
    originals = [r for r in known if r['form']=='10-K' and r['fp']=='FY']
    if not originals:
        return None
    end = max(r['period'] for r in originals)
    if quarantine and any(r['period']==end and r['form']=='10-K/A' for r in known):
        return None
    return min((r for r in originals if r['period']==end),
               key=lambda r:(visible(r),r['accepted'],r['adsh']))


def score(fields):
    if any(len(fields.get(t,()))!=1 for t in TAGS):
        return None
    c,n,a = [next(iter(fields[t])) for t in TAGS]
    if all(x.is_finite() for x in (c,n,a)) and a>0:
        return (c-n)/a


def facts(z, ends):
    vals = defaultdict(lambda:defaultdict(set))
    with z.open('num.txt') as f:
        assert f.readline().split()[:9] == b'adsh tag version ddate qtrs uom segments coreg value'.split()
        for line in f:
            adsh,tag,rest = line.split(b'\t',2)
            if tag not in TAGS or adsh not in ends:
                continue
            version,end,q,unit,seg,coreg,v,*_ = rest.split(b'\t')
            if (version.startswith(b'us-gaap/') and end==ends[adsh] and
                    q==(b'0' if tag==TAGS[2] else b'4') and unit==b'USD'
                    and not seg and not coreg and v):
                vals[adsh][tag].add(Decimal(v.decode()))
    return vals


def gate(total, valid, *, chain=False, listings=False, returns=False):
    return total>=500 and valid>=500 and valid<=total and valid*5>=total*4 and chain and listings and returns


def audit(year, digest, second):
    path = Path(f'.raw/{year}q1.zip')
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=digest:
            raise ValueError('unexpected archive hash')
    close = date.fromisoformat(CLOSE[year])
    groups = defaultdict(list)
    with zipfile.ZipFile(path) as z:
        with z.open('sub.txt') as f:
            header = f.readline().decode().split()
            for line in f:
                r = dict(zip(header,line.decode('latin1').rstrip('\r\n').split('\t'),strict=True))
                if r['form'] in ('10-K','10-K/A'):
                    groups[int(r['cik'])].append(r)
        universe = {k:v for k,v in groups.items() if any(r['form']=='10-K' and r['fp']=='FY' for r in v)}
        new = {k:v for k,v in universe.items() if k not in OLD}
        initial = {k:select(v,close,False) for k,v in new.items()}
        extra = Path(f'.raw/{year}q2.zip')
        with extra.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=second:
                raise ValueError('unexpected Q2 hash')
        with zipfile.ZipFile(extra) as archive, archive.open('sub.txt') as stream:
            header = stream.readline().decode().split()
            for line in stream:
                r = dict(zip(header,line.decode('latin1').rstrip('\r\n').split('\t'),strict=True))
                cik = int(r['cik'])
                if cik in new and r['form']=='10-K/A':
                    new[cik].append(r)
        safe = {k:select(v,close,True) for k,v in new.items()}
        vals = facts(z,{r['adsh'].encode():r['period'].encode() for r in initial.values() if r})
    counts = Counter()
    ids = set()
    for k,r in initial.items():
        if not r:
            counts['no_visible_recent_original']+=1
            continue
        fields = vals[r['adsh'].encode()]
        valid = score(fields) is not None
        counts['before_quarantine']+=int(valid)
        if safe[k] is None:
            counts['quarantined']+=1
        elif not valid:
            counts['unscorable']+=1
            for tag in TAGS:
                if len(fields[tag])!=1:
                    counts['missing_or_conflicting_'+tag.decode()]+=1
        else:
            ids.add(k)
    n = len(ids)
    result = dict(year=year,close=str(close),all_ciks=len(universe),excluded=len(universe)-len(new),
                  new_ciks=len(new),after_quarantine=n,coverage=n/len(new) if new else None,
                  numerical_gate=n>=500 and n*5>=len(new)*4,return_gate=gate(len(new),n),**counts)
    print(result,flush=True)
    return result,ids


if __name__=='__main__':
    records = [json.loads(s) for s in Path('requests.jsonl').read_text().splitlines()]
    results, sets = [], []
    for y in CLOSE:
        digest = next(r['sha256'] for r in records if r['url'].endswith(f'{y}q1.zip') and r.get('zip'))
        second = next(r['sha256'] for r in records if r['url'].endswith(f'{y}q2.zip') and r.get('zip'))
        summary,ids = audit(y,digest,second)
        results.append(summary)
        sets.append(ids)
    Path('audit.json').write_text(json.dumps(dict(cohorts=results,distinct_scored=len(set.union(*sets)),
        recurring_all_three=len(set.intersection(*sets)),returns=None),indent=2)+'\n')
