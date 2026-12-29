"""Audit a fixed set of BLS energy CPI releases without consulting returns."""
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import statistics
from zoneinfo import ZoneInfo

from collect_bls import CACHE, MONTHS, LOG, digest, entries

EAST = ZoneInfo('America/New_York')
PARTITIONS = ((0,36),(36,54),(54,72))


def one(pattern, text, name):
    result = re.findall(pattern,text,re.I|re.M)
    if len(result)!=1:
        raise ValueError(f'{name}: {len(result)} matches')
    return result[0]


def clock(header,url):
    # ET clock printed by the agency, never a receipt.
    zone,day = one(r'embargoed until\s+8:30\s*a\.m\. \((E[DS]?T)\)\s+(?:[A-Za-z]+,\s+)?([A-Za-z]+ \d+, \d{4})',header,'embargo')
    stamp = datetime.strptime(day,'%B %d, %Y').replace(hour=8,minute=30,tzinfo=EAST)
    if zone not in ('ET',stamp.tzname()) or not url.endswith(stamp.strftime('cpi_%m%d%Y.htm')):
        raise ValueError('timezone or URL date conflict')
    return stamp


def tenths(value):
    if not re.fullmatch(r'-?\d*\.\d',value):
        raise ValueError('invalid change')
    return int(Decimal(value)*10)


def extract(key,url,html):
    ref = datetime.strptime(key,'%Y-%m')
    month = ref.strftime('%B')
    start = html.lower().index('embargoed until')
    text = html[start:start+65000]
    header = ' '.join(text[:1800].split())
    stamp = clock(header,url)
    if not re.search(r'CONSUMER PRICE INDEX\W+'+ref.strftime('%B %Y')+r'\b',header,re.I):
        raise ValueError('reference month mismatch')
    if stamp.year*12+stamp.month != ref.year*12+ref.month+1:
        raise ValueError('release outside next month')
    body = html[html.index('Table A.'):][:18000]
    if not re.search(r'Seasonally adjusted changes from\s+preceding month',body,re.I):
        raise ValueError('invalid Table A heading')
    if 'cpi_pressa.h.' in body:
        sub = one(r'<th [^>]*id="cpi_pressa\.r\.1\.2"[^>]*>\s*<p [^>]*>Energy</p></th>([\s\S]*?)</tr>',body,'HTML Table A')
        raw = re.findall(r'<span class="datavalue">([^<]+)</span>',sub)
    else:
        body = body[:body.index('Energy commodities')]
        raw = one(r'^[ \t]*Energy\.{2,}[ \t]+([^\r\n]+)',body,'Table A').split()
    if len(raw)!=8:
        raise ValueError('expected 7 monthly changes then 12m')
    seq = list(map(tenths,raw))
    row = one(r'<th [^>]*id="cpipress1\.r\.1\.2"[^>]*>\s*<p [^>]*>Energy</p></th>([\s\S]*?)</tr>',html,'Table 1')
    vals = re.findall(r'<span class="datavalue">([^<]+)</span>',row)
    if len(vals)!=9 or tenths(vals[-1])!=seq[-2]:
        raise ValueError('Table 1 disagreement')
    plain = ' '.join(text.split())
    phrases = re.findall(r'energy index (rose|increased|declined|fell|decreased) (\d+\.\d) percent in '+month+r'\b',plain,re.I)
    prose = {tenths(v)*(1 if verb.lower() in ('rose','increased') else -1) for verb,v in phrases}
    simple_match = prose=={seq[-2]}
    more = re.findall(r'energy index (?:continued to rise|rose for the \w+ month in a row|declined slightly) in '+month+r',? (increasing|falling) (\d+\.\d) percent',plain,re.I)
    prose.update(tenths(v)*(1 if verb.lower()=='increasing' else -1) for verb,v in more)
    if re.search(r'energy index was unchanged in '+month+r'\b',plain,re.I):
        prose.add(0)
    upcoming = re.findall(r'is scheduled to be released on [A-Za-z]+, ([A-Za-z]+ \d+, \d{4}),? at 8:30\s*a\.m\. \((E[DS]?T)\)',plain,re.I)
    scheduled_next = None
    if len(upcoming)==1:
        day,zone = upcoming[0]
        planned = datetime.strptime(day,'%B %d, %Y').replace(hour=8,minute=30,tzinfo=EAST)
        if zone in ('ET',planned.tzname()):
            scheduled_next = planned.astimezone(timezone.utc).isoformat()
    return dict(month=key,scheduled_next=scheduled_next,history_tenths=seq[:6],embargo_utc=stamp.astimezone(timezone.utc).isoformat(),
                change_tenths=seq[-2],prior_tenths=seq[-3],prose_values=sorted(prose),
                simple_match=simple_match,prose_match=prose=={seq[-2]},
                reissue=bool(re.search(r'reissu|corrected|correction',header,re.I)),
                known_early_file_notice=key=='2024-04')


def sample(rows):
    if [r['month'] for r in rows]!=MONTHS:
        return dict(eligible=False,reason='incomplete or unordered')
    flags = [int(r['change_tenths']>0) for r in rows]
    groups = [[sum(flags[a:b]), b-a-sum(flags[a:b])] for a,b in PARTITIONS]
    if min(map(min,groups))<1:
        return dict(groups=groups,eligible=False,reason='empty arm')
    rho = [statistics.correlation(flags[:-k],flags[k:]) for k in (1,2,3)]
    effective = len(rows)/(1+2*sum(max(0,r) for r in rho))
    return dict(groups=groups,rho=rho,effective=effective,
                eligible=min(map(min,groups))>=6 and effective>=48)


def run():
    log = json.loads(LOG.read_text())
    urls = entries((CACHE/'index').read_text(errors='replace'))
    rows,errors = [],{}
    for k in MONTHS:
        meta = log.get(k,{})
        path = CACHE/k
        if not meta or 'error' in meta:
            errors[k] = meta.get('error','not acquired')
            continue
        if meta['url']!=urls[k] or digest(path)!=meta['sha256']:
            raise ValueError('source drift '+k)
        try:
            rows.append(extract(k,urls[k],path.read_text(errors='replace')))
        except ValueError as err:
            errors[k]=str(err)
    revisions = [b['month'] for a,b in zip(rows,rows[1:])
                 if MONTHS.index(b['month'])==MONTHS.index(a['month'])+1
                 and a['change_tenths']!=b['prior_tenths']]
    pairs = []
    changes = []
    unmatched_times = []
    lookup = {r['month']:r for r in rows}
    for row in rows:
        i = MONTHS.index(row['month'])
        for lag in range(1,min(i,6)+1):
            earlier = lookup.get(MONTHS[i-lag])
            if earlier is None:
                continue
            if lag==1 and earlier['scheduled_next']!=row['embargo_utc']:
                unmatched_times.append(row['month'])
            pairs.append((earlier['month'],row['month']))
            before,after = earlier['change_tenths'],row['history_tenths'][-lag]
            if before!=after:
                changes.append(dict(reference=earlier['month'],later=row['month'],
                                    before=before,after=after,flip=(before>0)!=(after>0)))
    return dict(flip_months=sorted({c['reference'] for c in changes if c['flip']}),
                comparisons=len(pairs),changed=len(changes),flips=sum(c['flip'] for c in changes),
                changed_months=len(set(c['reference'] for c in changes)),
                planned_time_unconfirmed=unmatched_times,changes=changes,parsed=len(rows), errors=errors, table_sign_sample=sample(rows),
                prior_disagreements=revisions,
                simple_matches=sum(r['simple_match'] for r in rows),
                prose_unconfirmed=[r['month'] for r in rows if not r['prose_match']],
                notice_flags=[r['month'] for r in rows if r['reissue'] or r['known_early_file_notice']],
                independent_receipts=0, performance_allowed=False, returns=None, rows=rows)


if __name__=='__main__':
    report = run()
    print({k:v for k,v in report.items() if k not in ('rows','changes')})
    Path('audit.json').write_text(json.dumps(report,indent=2)+'\n')
