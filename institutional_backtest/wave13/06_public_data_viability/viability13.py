"""Source checks only. Neither a broker, a data license nor a timestamp authority."""
import argparse
from datetime import date, datetime
from decimal import Decimal, localcontext
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import re
from treasury_probe import DATES, BASE

HERE=Path(__file__).resolve().parent
IB=HERE.parents[1]
PINS={
    HERE/'sources.json':'6a33b467bd913895e026b3d2373fc4aa04a114e79cc63d5753e2370d1af0f0b0',
    HERE/'aggregate_check.json':'2d73ec1ff0b836cfb100fccba603a7efbaa0ea9a94c660f8631ef8f354b1d0f2',
    HERE/'auctions.json':'8f555cd259ecb3f7391c0cdddb1e46362d4083c9c5219bb2341abe1454ecf899',
    HERE/'first_probe.json':'a18cf0aa14e78d46231b3974e5bacbf836edf8e62fb416c3d05d16cc690a618b',
    IB/'alpha_acceptance_contract.yaml':'8471d10228fe84fb38d566af232ff58f09bb59a2931f8829bf0c2ce950443a75',
    IB/'wave12/10_integration/global_ledger.json':'2be83d56d3134625d4a3aaf435cd022001ab53d2065f535450d6e2af4d15f260',
}


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def pinned(path):
    data=path.read_bytes()
    check(hashlib.sha256(data).hexdigest()==PINS[path],'drift: '+path.name)
    return data


def bills(rows):
    check(len(rows)==len(DATES),'coverage')
    ids=set()
    hashes=set()
    results=[]
    with localcontext() as ctx:
        ctx.prec=30
        for i,(day,row) in enumerate(zip(DATES,rows)):
            check('error' not in row and row['status']==200 and
                  row['url']==BASE.format(day,1 if i==0 else 2),'document')
            check(re.fullmatch('[a-f0-9]{64}',row['sha256']) and row['sha256'] not in hashes,'hash')
            hashes.add(row['sha256'])
            f=row['facts']
            check(f['security'] not in ids and re.fullmatch('912[A-Z0-9]{6}',f['security']),'identifier')
            ids.add(f['security'])
            auction,issue,maturity=(date.fromisoformat(f[k]) for k in ('auction','issue','maturity'))
            check(auction.strftime('%Y%m%d')==day and auction<issue and (maturity-issue).days==91,'dates')
            check(re.fullmatch(r'[0-9]+\.[0-9]{6}',f['price']) and
                  re.fullmatch(r'[0-9]+\.[0-9]{3}',f['discount_pct']),'units')
            p=Decimal(f['price'])
            expected=Decimal(100)-Decimal(f['discount_pct'])*91/360
            difference=abs(expected-p)
            check(p>0 and difference<=Decimal('0.000001'),'price identity')
            observed=datetime.fromisoformat(row['observed_host_utc'])
            modified=parsedate_to_datetime(row['modified'])
            check(observed.utcoffset() is not None and observed.date()>=auction,'clock')
            results.append(dict(auction=str(auction),
                htm_gross_pct=str(((100/p-1)*100).quantize(Decimal('0.000001'))),
                price_abs_error=str(difference.quantize(Decimal('0.000000001'))),
                http_modified_after_maturity=modified.date()>maturity))
    return results


STOCK_FIELDS={'license','ai_scope','pit_members','raw_opens','actions','exits','halts',
              'fills','impact','borrow_or_long_only','vintage','independent_replay'}
CONTRACT_FIELDS={'economic_null','universe','costs','label','horizon','split','embargo',
                 'custodian','receipt','execution','sampling','stopping','multiplicity'}


def valid_proofs(obj,names):
    return (type(obj) is dict and set(obj)==names and
            all(type(h) is str and re.fullmatch('[a-f0-9]{64}',h) and len(set(h))>1
                for h in obj.values()) and len(set(obj.values()))==len(names))


def level(row):
    if row.get('scope')=='stock' and row.get('rights')=='open' and valid_proofs(
            row.get('proofs'),STOCK_FIELDS):
        return 'execution_review'
    if row.get('scope') in ('academic','cashflow') and all(row.get(k) for k in
            ('rights','ai','time','check','links')):
        return 'historical_only'
    return 'blocked'


def forward(lock,prior):
    """One closed review interval per candidate. Always require independent review."""
    for field in ('id','signal'):
        check(re.fullmatch('[A-Za-z_0-9.-]+',lock[field]),'identity')
    check(lock['id'].casefold() not in {x.casefold() for x in prior['ids']},'repeat')
    check(lock['signal'].casefold() not in {x.casefold() for x in prior['signals']},'unchanged mechanism')
    times=[prior['last_exit']]+[lock[k] for k in ('frozen','first_observation','last_exit','review')]
    stamps=[datetime.fromisoformat(s) for s in times]
    check(all(t.utcoffset() is not None for t in stamps) and
          all(a<b for a,b in zip(stamps,stamps[1:])),'sequence')
    check(valid_proofs(lock.get('proofs'),CONTRACT_FIELDS),'contracts')
    check(set(lock)=={'id','signal','frozen','first_observation','last_exit','review','proofs',
                      'prior_pin','batch_attempts'},'unexpected field')
    check(lock['prior_pin']==hashlib.sha256(json.dumps(prior,sort_keys=True,
          separators=(',',':'),allow_nan=False).encode()).hexdigest(),'prior binding')
    n=lock['batch_attempts']
    check(type(n) is int and n>=1,'count')
    floor=prior['floor']
    check(type(floor) is int and floor>=max(59,len(prior['ids'])),'prior')
    return dict(status='independent_review_required',verified_days=0,capital=0,
                denominator=floor+max(5,n),overflow=n>5,halt=n>5)


def audit():
    pinned(IB/'alpha_acceptance_contract.yaml')
    prior=json.loads(pinned(IB/'wave12/10_integration/global_ledger.json'))
    check((prior['total'],prior['denominator'],prior['budget_halt'])==(58,59,['02']),'ledger')
    rejected=json.loads(pinned(HERE/'first_probe.json'))
    results=bills(json.loads(pinned(HERE/'auctions.json')))
    data=json.loads(pinned(HERE/'sources.json'))
    panel=json.loads(pinned(HERE/'aggregate_check.json'))
    check(panel['status']=='metadata_only' and panel['http']==200,'panel access')
    cells=panel['rows']*panel['series']
    check(0<=panel['null_cells']<cells and not panel['month_breaks'] and
          not panel['empty_series'] and not panel['nonfinite'],'panel integrity')
    return dict(prior_ids=58,prior_floor=59,prior_halt=['02'],new_trials=0,
                aggregate={'months':panel['rows'],'series':panel['series'],
                'null_cells':panel['null_cells'],'observed_cells':cells-panel['null_cells'],
                'null_share':round(panel['null_cells']/cells,8),'verified_first_vintage':False},
                first_term_failures=sum('error' in r for r in rejected),diagnostic=results,
                source_levels={k:level(v) for k,v in data.items()},verified_days=0,
                stock_admission=False,alpha_found=False,capital=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--require-stock',action='store_true')
    opts=parser.parse_args()
    result=audit()
    print(json.dumps(result,indent=2,sort_keys=True))
    raise SystemExit(2 if opts.require_stock and not result['stock_admission'] else 0)
