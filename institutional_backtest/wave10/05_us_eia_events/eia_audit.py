"""No price reads. Dated archive and current edition are diagnostics only."""
from datetime import date, datetime, timedelta
from pathlib import Path
import hashlib
import json
import re
from statistics import correlation
import subprocess

from acquire import CACHE, LOG, keys

START = date(2024,12,27)
WEEK = timedelta(days=7)


def diagnostic(flags):
    n = len(flags)
    count = sum(flags)
    if n != 53 or min(count,n-count)<5:
        return dict(sample_pass=False, effective=None)
    rho = [correlation(flags[:-k],flags[k:]) for k in range(1,5)]
    eff = n/(1+2*sum(max(0,r) for r in rho))
    return dict(draws=count, others=n-count, rho=rho, effective=eff,
                sample_pass=min(count,n-count)>=20 and eff>=40)


def history(path):
    rows = {}
    for line in path.read_text().split('</tr>'):
        year = re.search(r'(2024|2025)-[A-Z][a-z]{2}',line)
        if year:
            for day,value in re.findall(r"B5'>(\d\d/\d\d).*?B3'>(\d+,\d+)",line,re.S):
                d = datetime.strptime(year[1]+day,'%Y%m/%d').date()
                if d in rows:
                    raise ValueError('duplicate week')
                rows[d] = int(value.replace(',',''))
    return rows


def extract(path, issue, week):
    plain = ' '.join(subprocess.check_output(['pdftotext','-l','6',path,'-'],text=True).split())
    for label,expected in [('Release Date:',issue),('Data for Week Ended:',week)]:
        matches = re.findall(label+r' ([A-Za-z]+ \d+, \d{4})',plain)
        if len(matches)!=1 or datetime.strptime(matches[0],'%B %d, %Y').date()!=expected or issue<=week:
            raise ValueError(label)
    layout = subprocess.check_output(['pdftotext','-layout','-l','12',path,'-'],text=True)
    table = re.findall(r'Commercial \(Excluding SPR\)\d+ [.\s]+(\d+\.\d)\s+(\d+\.\d)\s+(-?\d+\.\d)',layout)
    if len(table)<2 or len(set(table))!=1:
        raise ValueError('table '+str(table))
    now, prev, delta = [round(float(v)*1000) for v in table[0]]
    summary = re.findall(r'commercial crude oil inventories \(excluding those in the Strategic Petroleum Reserve\) (increased|decreased) by (\d+(?:\.\d)?) million barrels',plain)
    match = len(summary)==1 and round(float(summary[0][1])*1000)*(1 if summary[0][0]=='increased' else -1)==delta
    meta = subprocess.check_output(['pdfinfo','-isodates',path],text=True)
    mod = re.findall(r'ModDate:\s+(\S+)',meta)
    return dict(week=str(week), release=str(issue), mod=mod[0] if mod else None,
                summary_match=match, current=now, prior=prev, delta=delta)


def audit():
    sources = json.loads(LOG.read_text())
    dates = keys(CACHE/'index')
    if sorted(set(sources)-{'index','latest'})!=dates or len(dates)!=53:
        raise ValueError('incomplete dates')
    latest = history(CACHE/'latest')
    values = [latest[START+i*WEEK] for i in range(-1,53)]
    if hashlib.sha256(json.dumps(values).encode()).hexdigest()!=sources['latest']['slice_sha256']:
        raise ValueError('current series drift')
    rows, errors = [], {}
    for i,k in enumerate(dates):
        path = CACHE/k
        if 'error' in sources[k]:
            errors[k] = sources[k]['error']
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sources[k]['sha256']:
            raise ValueError(k)
        week = START+i*WEEK
        try:
            row = extract(path,date.fromisoformat(k.replace('_','-')),week)
        except ValueError as exc:
            errors[k]=str(exc)
            continue
        row['latest_match'] = (abs(row['current']-latest[week])<=50 and
                               abs(row['delta']-(latest[week]-latest[week-WEEK]))<=50)
        if rows and rows[-1]['week']==str(week-WEEK):
            row['prior_match'] = rows[-1]['current']==row['prior']
        rows.append(row)
    counts = {k:sum(r.get(k,False) for r in rows) for k in ['summary_match','prior_match','latest_match']}
    return dict(issues=len(dates), parsed=len(rows), errors=errors, counts=counts,
                modified_later=[r['release'] for r in rows if r['mod'] and r['mod'][:10]>r['release']],
                table_sample=diagnostic([int(r['delta']<0) for r in rows]),
                authenticated_first_prints=0, performance_allowed=False, rows=rows)


if __name__=='__main__':
    report = audit()
    print({k:v for k,v in report.items() if k!='rows'})
    Path('audit.json').write_text(json.dumps(report,indent=2)+'\n')
