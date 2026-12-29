"""Bibliographic diagnostics only. No economic data or candidate execution."""
import calendar
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parents[1] / 'wave14' / '03_osap_metadata_review_b'
FIRST = 'AM AOP Activism1 AdExp AgeIPO AnnouncementReturn'.split()


def read(name):
    return json.loads((HERE/name).read_text(encoding='utf8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def last_possible(text):
    """End of the stated precision. This cannot recover a missing month or day."""
    if text is None:
        return None
    if not isinstance(text,str):
        raise ValueError('date text only')
    if len(text)==4 and text.isascii() and text.isdigit():
        return date(int(text),12,31).isoformat()
    if len(text)==7:
        d=date.fromisoformat(text+'-01')
        if d.isoformat()[:7]!=text:
            raise ValueError('noncanonical month')
        return d.replace(day=calendar.monthrange(d.year,d.month)[1]).isoformat()
    d=date.fromisoformat(text)
    if d.isoformat()!=text:
        raise ValueError('noncanonical date')
    return text


def publisher_marker(raw):
    if raw is None:
        return None
    text=raw.removeprefix('First published: ')
    for fmt in ('%d %B %Y','%B %Y'):
        try:
            d=datetime.strptime(text,fmt).date()
        except ValueError:
            continue
        return d.isoformat() if fmt.startswith('%d') else d.isoformat()[:7]
    raise ValueError('marker format')


def complete_months(last,first_use='2009-01-01'):
    if last is None:
        return None
    a,b=date.fromisoformat(last),date.fromisoformat(first_use)
    if b.day!=1:
        raise ValueError('expected first of month')
    return 12*(b.year-a.year)+b.month-a.month-1


def group_map(groups):
    out={}
    for label,ids in groups.items():
        for key in ids:
            if key in out:
                raise ValueError('multiple bibliographic keys')
            out[key]=(label,sorted(ids,key=lambda v:v.encode('ascii')))
    return out


def queue(rows):
    eligible=[k for k,y,e,_ in rows if max(y,e)<=2007]
    if len(eligible)!=139 or len(set(eligible))!=139 or not set(FIRST)<=set(eligible):
        raise ValueError('unresolved set drift')
    return FIRST+sorted(set(eligible)-set(FIRST),key=lambda v:v.encode('ascii'))


def bounds(end_year,exact_month,marker):
    if exact_month is not None and (len(exact_month)!=7 or int(exact_month[:4])!=end_year):
        raise ValueError('end year conflict')
    sample=last_possible(exact_month if exact_month else str(end_year))
    latest=last_possible(marker)
    if marker and len(marker)==4:
        raise ValueError('journal year alone cannot date public release')
    if latest and exact_month and latest[:7]<exact_month:
        raise ValueError('version conflict')
    return dict(sample_upper=sample,
                sample_basis='paper_month' if exact_month else 'dictionary_year_conditional',
                paper_public_upper=latest,
                paper_gap_floor_months=complete_months(latest),
                exact_first_public=None)


def run():
    lock=read('order.json')
    path=PREV/'metadata.json'
    if digest(path)!=lock['source_sha256']:
        raise ValueError('metadata drift')
    source=json.loads(path.read_text())
    raw=source['metadata']
    order=queue(raw)
    if order!=lock['ids']:
        raise ValueError('review order drift')
    groups=group_map(source['bibliography_keys'])
    if set(groups)!=set(order):
        raise ValueError('unmapped identifier')
    pri=read('priority.json')
    leads=read('publisher_leads.json')
    if list(pri)!=FIRST or not set(leads)<=set(order[6:]):
        raise ValueError('priority mismatch')
    lookup={r[0]:r[1:] for r in raw}
    results=[]
    for key in order:
        year,end,side=lookup[key]
        label,ids=groups[key]
        p=pri.get(key,{})
        url,stamp,pages=leads.get(key,(None,None,None))
        basis='priority' if p else ('publisher_lookup_only' if url else 'metadata_only')
        marker=p.get('public_marker') if p else publisher_marker(stamp)
        if p and int(p['issue'][:4])!=year:
            raise ValueError('article year mismatch')
        if marker and int(marker[:4])<year-1:
            raise ValueError('unexpected version')
        row=dict(id=key,scope=basis,citation_key=label,
                 check_same_source=ids if len(ids)>1 else [],
                 dictionary_sign=side,original_direction_verified=False,
                 sample_end_month=p.get('sample_end'),journal_issue=p.get('issue'),
                 publisher_date_marker=marker,doi=p.get('doi'),pages=p.get('pages',pages),
                 publisher_url='https://doi.org/'+p['doi'] if p else url,
                 **bounds(end,p.get('sample_end'),marker if p else None))
        row['conditional_lead_upper']=last_possible(marker) if not p else None
        # Never promote an approximate time, journal issue or dictionary sign.
        missing=['first_public_exact','original_formula_orientation','mechanism_and_prior_clearance']
        if not row['sample_end_month']:
            missing.append('sample_end_month')
        if not p:
            missing.extend(['source_identity_review','journal_issue_verified'])
        if key=='AOP':
            missing.append('publication_chronology_conflict')
        row.update(gaps=missing,decision='BLOCKED')
        results.append(row)
    return dict(status='STOP_BEFORE_RETURNS',trials_added=0,qualified=0,prior_registered=61,
                denominator_unchanged=69,prospective_days_added=0,rows=results)


if __name__=='__main__':
    print(json.dumps(run(),indent=1,ensure_ascii=False))
