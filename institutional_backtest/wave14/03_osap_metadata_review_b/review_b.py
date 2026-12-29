"""OSAP literature-only review. No return file readers or selection by outcomes."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
ORDER = '844246c5627125ef11a803f6e24ab7efa5cac05656aaccb69183acbcef6598a4'
FIELDS = ['Acronym','Year','SampleEndYear','Sign']


def check_order(rows):
    ids=[r[0] for r in rows]
    if not all(isinstance(k,str) and k.isascii() and k.strip()==k for k in ids):
        raise ValueError('raw ASCII identifiers only')
    if len(ids)!=212 or ids!=sorted(set(ids)) or hashlib.sha256(
            ('\n'.join(ids)+'\n').encode('ascii')).hexdigest()!=ORDER:
        raise ValueError('identifier drift')


def month(text):
    if not isinstance(text,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}',text):
        raise ValueError('explicit YYYY-MM required')
    d=date.fromisoformat(text+'-01')
    return 12*d.year+d.month


def timing(end,first,publication,warmup='2009-01'):
    latest=max(map(month,(end,first,publication)))
    gap=month(warmup)-latest-1
    return latest<=month('2007-12') and gap>=12


def leaders(entries):
    """Transitive DOI or mechanism links. No fallback if ASCII leader is blocked."""
    parent={k:k for k in entries}
    def root(k):
        while parent[k]!=k:
            k=parent[k]
        return k
    seen={}
    for key in sorted(entries,key=lambda k:k.encode('ascii')):
        for field in ('doi','mechanism_id'):
            v=entries[key].get(field)
            if not v:
                continue
            if field=='doi':
                v=v.strip().lower().removeprefix('https://doi.org/')
            a,b=root(key),root(seen.setdefault((field,v),key))
            parent[max(a,b)]=min(a,b)
    return {k:root(k) for k in parent}


def blockers(record):
    blocked=[]
    if not record.get('doi') or not record.get('doi_original_confirmed'):
        blocked.append('original_doi')
    if not record.get('mechanism_id') or record.get('distinct_from_old') is not True:
        blocked.append('unique_mechanism_prior_overlap')
    if record.get('original_sign') not in (-1,1) or isinstance(record.get('original_sign'),bool) or (
            record.get('original_sign')!=record.get('osap_sign')):
        blocked.append('original_orientation')
    if record.get('exact_definition') is not True:
        blocked.append('substitution_unresolved')
    for key in ('sample_end','first_public','publication'):
        if not record.get(key) or not record.get(key+'_citation'):
            blocked.append(key)
    if not any(k in blocked for k in ('sample_end','first_public','publication')):
        try:
            if not timing(record['sample_end'],record['first_public'],record['publication']):
                blocked.append('cutoff_or_gap')
        except ValueError:
            blocked.append('invalid_month')
    return blocked


def audit():
    info=json.loads((ROOT/'metadata.json').read_text())
    biblio=json.loads((ROOT/'bibliography.json').read_text())
    if info['metadata_fields']!=FIELDS:
        raise ValueError('wrong projection')
    check_order(info['metadata'])
    groups=info['bibliography_keys']
    lookup={k:v[0] for v in groups.values() for k in v}
    if sum(map(len,groups.values()))!=len(lookup):
        raise ValueError('nonunique citation grouping')
    if set(lookup)!={k for k,y,end,s in info['metadata'] if max(y,end)<=2007}:
        raise ValueError('incomplete screening')
    records={}
    for key,year,last,sign in info['metadata']:
        if max(year,last)>2007:
            records[key]={'state':'EXCLUDE_YEAR','reason':'OSAP year or sample end after 2007'}
            continue
        lead=lookup[key]
        bib=biblio.get(lead,{})
        # A related paper's observed issue, posting and end year do not prove
        # the exact original definition, first public release or last month.
        record={'osap_sign':sign,'citation_lead':lead}
        if key==lead and bib.get('doi'):
            record['doi']=bib['doi']
        record['state']='BLOCKED'
        record['gaps']=blockers(record)
        record['review']='partial' if key==lead and 'mechanism' in bib else (
            'bibliographic_lead' if bib else 'unverified')
        records[key]=record
    return {'status':'STOP_BEFORE_RETURNS','order_sha256':ORDER,'records':records,
            'year_excluded':sum(v['state']=='EXCLUDE_YEAR' for v in records.values()),
            'unresolved':sum(v['state']=='BLOCKED' for v in records.values()),
            'confirmed_mechanisms':0,'minimum':20,'new_trials':0,'eligible':[],
            'reason':'No independently complete first-publication and original direction dossiers.'}


if __name__=='__main__':
    print(json.dumps(audit(),indent=1,ensure_ascii=False))
