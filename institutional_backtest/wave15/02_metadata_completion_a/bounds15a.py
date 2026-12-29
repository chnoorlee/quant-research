"""Metadata-only, no economic test. Upper bounds never admit a factor."""
from calendar import monthrange
from datetime import date
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
CAT = HERE.parents[1]/'wave14/02_osap_metadata_review_a/catalogue.json'


def read(name):
    return json.loads((HERE/name).read_text())


def month_end(s):
    d = date.fromisoformat(s+'-01')
    return d.replace(day=monthrange(d.year,d.month)[1])


def full_months(end, start=date(2009,1,1)):
    if start.day!=1:
        raise ValueError('first day required')
    return max(0,12*(start.year-end.year)+start.month-end.month-1)


def bounds(paper):
    # A date-stamped, publicly published journal version proves that this
    # paper and its own completed analysis existed no later than that date.
    online = paper['online']
    upper = date.fromisoformat(online) if online else None
    if upper and paper['paper_end'] and month_end(paper['paper_end'])>upper:
        raise ValueError('impossible publication chronology')
    return {
        'first_public_exact':None,
        'paper_public_upper':online,
        'paper_complete_months':full_months(upper) if upper else None,
        'issue_month_end_if_timely':month_end(paper['issue']).isoformat()
            if not paper.get('issue_conflict') else None,
        'author_direction_verified':False,
        'replication_identity_verified':False,
        'variant_time_gate':False,
        'strict_wave14':'BLOCKED'
    }


def run():
    raw=json.loads(CAT.read_text())
    if len(raw)!=212 or len({k for k,_,_ in raw})!=212:
        raise ValueError('catalogue')
    cohort={k:(y,s) for k,y,s in raw if max(y,s)<=2007}
    first=read('preregistration.json')['priority']
    papers=read('evidence.json')
    queue=first+sorted(set(cohort)-set(first),key=lambda x:x.encode('ascii'))
    more=read('followup.json')
    if len(cohort)!=139 or queue[:12]!=first+list(more) or first!=list(papers):
        raise ValueError('order changed')
    rows=[]
    for k in queue:
        year,sy=cohort[k]
        conditional=date(sy,12,31)
        rows.append([k,conditional.isoformat(),full_months(conditional),
                     'paper_review' if k in first else 'lead' if k in more else 'unverified'])
    return dict(priority={k:bounds(v) for k,v in papers.items()},
                queue_fields=['symbol','catalogue_only_conditional_end','conditional_months','review_stage'],
                queue=rows,strict_eligible=[],future_admissions=[],new_trials=0,
                decision='STOP_NO_REOPEN')


if __name__=='__main__':
    print(json.dumps(run(),indent=1))
