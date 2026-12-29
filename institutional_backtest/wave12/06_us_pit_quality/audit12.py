"""Independent offline review. Never reads prices, labels or candidate results."""
from datetime import date, datetime, timedelta
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
IB = HERE.parents[1]
PINS = {
 'alpha_acceptance_contract.yaml':'8471d10228fe84fb38d566af232ff58f09bb59a2931f8829bf0c2ce950443a75',
 'results/research_ledger.json':'4830d75538987d93faf30263bd66414c6678d4b099e5bda901678dfa6c9d7d84',
 'next_wave/06_us_pit_quality/evidence.json':'dd28367b3ff6933fc43fc88ab0a0c9937f53a7ec29387f0c1f50675274d49eda',
 'next_wave/integration/ledger.json':'e1b82822b2f77da0447323d541ee655741b0c01a295b88f908e8bd67cfa2d335',
 'wave10/10_integration/global_ledger.json':'16ede5983a01182f637f45c81cdafac614b4b4552a3ad856d9c7073df0d7e020',
 'wave11/10_integration/candidate_ledger.json':'6cf3895dabc1b21ff6904396bf3377f0d0b63ec3d1636d791e65d3bbf701045c',
}
INTAKE = 'f5fe523c781ca898b0551054ac47b100f5384140ad8cd9f452059f2eb779bfc0'
FACTS = '60d4061a2dae90b1a83df3fb535aad730a41367402481bc60968f7d8500f66a7'


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def pinned(path, pin):
    raw = path.read_bytes()
    check(hashlib.sha256(raw).hexdigest()==pin,'changed input '+path.name)
    return raw


def identity(x):
    check(type(x) is str and re.fullmatch('[A-Za-z0-9_.-]+',x),'invalid identifier')
    return x.lower()


def history():
    files = [pinned(IB/k,v) for k,v in PINS.items()]
    root, original, w9, w10, w11 = map(json.loads,files[1:])
    ids = [i for group in original['history']['ids'].values() for i in group]
    check(len(ids)==root['global_nonbaseline_trial_count']==42,'original')
    ids.extend(r['id'] for rows in w9['markets'].values() for r in rows if r['trial'])
    check(len(ids)==w9['global_registered_trials']==w10['prior']==49,'wave9')
    ids.extend(c['id'] for r in w10['entries'] if r['kind']=='new' for c in r['record']['candidates'])
    check(len(set(map(identity,ids)))==len(ids)==w10['total']==w11['prior']==50,'wave10')
    check(w11['new']==w11['verified_prospective_days']==w11['historical_survivors']==0 and
          w11['alpha_found'] is False,'wave11')
    return ids


def budget(old, rows):
    check(len(rows)==10 and sorted(r[:2] for r in rows)==[f'{i:02}' for i in range(1,11)],'missing role')
    ids = [item for row in rows.values() for item in row['ids']]
    seen = set(map(identity,old))
    duplicate = []
    for item in ids:
        name = identity(item)
        if name in seen:
            duplicate.append(item)
        seen.add(name)
    overflow = [k for k,r in rows.items() if len(r['ids'])>1]
    denominator = len(old)+max(9,len(ids))
    return dict(ids=ids, prior=len(old), registered=len(old)+len(ids), overflow=overflow,
                duplicate=duplicate, denominator=denominator,
                bonferroni=str(Fraction(1,20*denominator)), promotion=False,
                status='HALT' if overflow or duplicate else 'REVIEW_ONLY')


def adjust(ids, pvalues, denominator):
    """Whole frozen family. Missing evidence remains untested, padded only inside correction."""
    check(ids and len(set(map(identity,ids)))==len(ids) and set(ids)==set(pvalues),'incomplete family')
    check(type(denominator) is int and denominator>=50+max(9,len(ids)),'denominator')
    vals = {}
    for key,p in pvalues.items():
        check(p is None or (type(p) in (int,float) and math.isfinite(p) and 0<=p<=1),'invalid p')
        vals[key] = Fraction(1 if p is None else str(p))
    result = {}
    running = Fraction(1)
    for rank,k in reversed(list(enumerate(sorted(ids,key=vals.get),1))):
        running = min(running,vals[k]*len(ids)/rank)
        result[k] = None if pvalues[k] is None else {
          'bh':str(running),'bonferroni':str(min(Fraction(1),vals[k]*denominator))}
    return result


def prospective_cap(n):
    check(type(n) is int and n>50,'index')
    return Fraction(1,20*n*(n+1))


def weekdays(start,end):
    return sum((start+timedelta(days=i)).weekday()<5 for i in range((end-start).days+1))


def calendars():
    d = json.loads(pinned(HERE/'calendar_facts.json',FACTS))
    days = [date(2027,m,int(s.rstrip('*'))) for m,month in
            enumerate(d['CFTC_2027_tentative_monthly_days'],1) for s in month]
    check(days==sorted(set(days)),'CFTC dates')
    wed = [date(2027,1,6)+timedelta(weeks=i) for i in range(52)]
    delays = []
    for a,b,weekday,time in d['EIA_2026_exception_schedule']:
        ref, event = (datetime.strptime(s,'%B %d, %Y') for s in (a,b))
        check(weekday=='Thursday' and event.weekday()==3 and time=='12:00 p.m.','schedule')
        delays.append(int((event.replace(hour=12)-(ref+timedelta(days=5,hours=10,minutes=30))).total_seconds()/60))
    return dict(cftc_tentative_wednesday_slots=len(set(days)&set(wed)),
                cftc_missing=[str(d) for d in wed if d not in days], eia_2026_exception_minutes=delays)


def feasibility():
    q = [weekdays(date(2026,m,1),date(2026,m+3,1)-timedelta(days=1)) for m in (4,7)]
    window = weekdays(date(2026,7,1),date(2026,12,15))
    # Give the last block unlimited run-off. Preceding blocks need all holding intervals.
    return dict(role01={'cohort_years':2,'required':20},
                role02={'weekday_upper':q,'max_disjoint_per_quarter':[1+(n-1)//20 for n in q],
                        'required_each':24},
                role03={'weekday_upper_including_runoff':window,'max_disjoint_10_session_components':
                        1+(window-1)//10,'required':20},
                role09={'bootstrap_min_p':'1/100000','three_split_cutoff_at_59':'1/3540',
                        'supplemental_only_three_split_cap_at_59':str(prospective_cap(59)/3)})


def sources():
    evidence = json.loads(pinned(HERE/'sources.json','8798431f60e0aa75b040258b93038e9fc4e3c190047514931d0817234792f032'))
    tiers = {}
    for source, row in evidence.items():
        check(row['rights'] and row['version'] and row['clock'] and row['links'],'missing provenance')
        tiers.setdefault(row['tier'],[]).append(source)
    return dict(tiers=tiers, complete_security_chains=0, executable_panels=0,
                limitation='Documentation-only audit. Neither original price and exit chains nor auction allocations supplied.')


def report(verify_siblings=False):
    intake = json.loads(pinned(HERE/'intake.json',INTAKE))
    if verify_siblings:
        for k,r in intake['roles'].items():
            pinned(HERE.parent/k/'preregistration.json',r['sha256'])
    old = history()
    batch = budget(old,intake['roles'])
    return dict(registration_cutoff=intake['host_utc'],prior_ids=old,batch=batch,
                no_inference=adjust(batch['ids'],dict.fromkeys(batch['ids']),batch['denominator']),
                calendars=calendars(),feasibility=feasibility(),sources=sources(),verified_prospective_days=0,
                historical_survivors=0,capital=0,alpha_found=False)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--integrated',action='store_true')
    parser.add_argument('--require-admission',action='store_true')
    args = parser.parse_args()
    print(json.dumps(report(args.integrated),indent=2,sort_keys=True))
    sys.exit(2 if args.require_admission else 0)
