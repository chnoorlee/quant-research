"""Reviewer A. No return-file reader and no strategy-level authorization."""
import json
import re
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parent


def load(name):
    return json.loads((ROOT/name).read_text())


def verify_source(rows):
    if len(rows)!=331 or any(set(r)!={'Acronym','Cat.Signal','Authors','Year','SampleEndYear'} for r in rows):
        raise ValueError('unexpected projection')
    data=sorted((r['Acronym'],r['Year'],r['SampleEndYear'],r['Authors'])
                for r in rows if r['Cat.Signal']=='Predictor')
    if [list(r[:3]) for r in data]!=load('catalogue.json') or [r[3] for r in data[:12]]!=[r[1] for r in load('papers.json')]:
        raise ValueError('catalogue drift')


def isolated(last_month,first_public,published,start='2009-01'):
    if not all((last_month,first_public,published)):
        return False
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}',last_month):
        return False
    end=max(date.fromisoformat(last_month+'-01'),date.fromisoformat(first_public),date.fromisoformat(published))
    beginning=date.fromisoformat(start+'-01')
    return end<date(2008,1,1) and (beginning.year-end.year)*12+beginning.month-end.month-1>=12


def review():
    catalogue=load('catalogue.json')
    papers=load('papers.json')
    ids=[r[0] for r in catalogue]
    if len(ids)!=212 or sorted(set(ids))!=ids or not all(i.isascii() for i in ids):
        raise ValueError('universe changed')
    if [p[0] for p in papers]!=ids[:12]:
        raise ValueError('review order')
    seen={}
    rows=[]
    for i,(key,year,sample) in enumerate(catalogue):
        reasons=[]
        if year>2007: reasons.append('publication_year_after_cutoff')
        if sample>2007: reasons.append('sample_year_after_cutoff')
        if i<len(papers):
            _,_,doi,formal,month,mechanism,_,_=papers[i]
            for group in ((doi or '').lower(),mechanism):
                if group:
                    leader=seen.setdefault(group,key)
                    if leader!=key and 'overlap:'+leader not in reasons:
                        reasons.append('overlap:'+leader)
            if not doi or key=='AccrualsBM': reasons.append('doi_unconfirmed')
            if not formal or len(formal)!=10: reasons.append('formal_day_unconfirmed')
            reasons.extend(['exact_variant_end_unconfirmed','public_debut_unconfirmed',
                            'author_orientation_unconfirmed','legacy_overlap_unresolved'])
        else:
            reasons.append('primary_unreviewed')
        rows.append([key,'YEAR_VETO' if max(year,sample)>2007 else 'BLOCKED',reasons])
    return dict(eligible=[],stop=True,new_trials=0,rows=rows)


if __name__=='__main__':
    print(json.dumps(review(),ensure_ascii=False,indent=1))
