"""Offline research lock. Caller must authenticate external pins and session evidence."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from audit12 import check, identity, report, prospective_cap

BINDINGS = ('formula','costs','source_license','pit_universe','calendar',
            'execution','endpoint','test','stopping','independent_custodian')


def key(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def stamp(x):
    check(type(x) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z',x),'UTC seconds')
    return datetime.strptime(x,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def pin(value):
    check(type(value) is str and re.fullmatch('[a-f0-9]{64}',value) and len(set(value))>1,'invalid pin')


def genesis():
    r = report()
    return dict(registry=key(r), ids=r['prior_ids']+r['batch']['ids'],
                floor=r['batch']['denominator'], locks=[], statuses=[],
                watermark=r['registration_cutoff'][:19]+'Z')


def bind(state, trusted, plan):
    """Reserve a whole research window including label tails before receiving new data."""
    check(key(state)==trusted,'prior anchor')
    check(set(plan)=={'id','mechanism','sessions','freeze','embargo','bindings'},'fields')
    check(set(plan['bindings'])==set(BINDINGS),'contracts')
    for h in plan['bindings'].values():
        pin(h)
    name = identity(plan['id'])
    check(name not in set(map(identity,state['ids'])),'repeated id')
    mechanism = identity(plan['mechanism'])
    check(all(identity(x['mechanism'])!=mechanism for x in state['locks']),'repeated mechanism')
    check('reserved' not in state['statuses'],'earlier lock open')
    check(all(x['bindings']['formula'] != plan['bindings']['formula']
              for x in state['locks']),'identical formula')
    reserved = {(identity(row['asset']),row['open'][:10])
                for p in state['locks'] for row in p['sessions']}
    freeze = stamp(plan['freeze'])
    check(freeze > stamp(state['watermark']),'backdated')
    gap = plan['embargo']
    check(type(gap) is int and gap>=1,'embargo')
    sessions = plan['sessions']
    check(type(sessions) is list and sessions,'no sessions')
    prev = freeze
    splits = []
    days = set()
    for row in sessions:
        check(set(row)=={'asset','open','close','label_end','split'},'session')
        identity(row['asset'])
        start, close, end = map(stamp,[row['open'],row['close'],row['label_end']])
        check(prev<start<close<=end and start.weekday()<5,'session order')
        check(start.date()==close.date() and start.date() not in days,'one daytime session')
        days.add(start.date())
        check((identity(row['asset']),row['open'][:10]) not in reserved,'prior sample')
        prev=close
        splits.append(row['split'])
    required = ['development','purge','validation','purge','confirmation']
    from itertools import groupby
    groups = [(label,len(list(group))) for label,group in groupby(splits)]
    check([s for s,_ in groups]==required and groups[1][1]>=gap and groups[3][1]>=gap,'split order')
    last = len(sessions)-1
    for i in reversed(range(len(sessions))):
        row = sessions[i]
        if i==len(sessions)-1 or splits[i+1]!=splits[i]:
            last = i
        if row['split']=='purge':
            continue
        check(stamp(row['label_end'])<=stamp(sessions[last]['close']),'label crossing')
    return dict(state, ids=state['ids']+[name],locks=state['locks']+[json.loads(json.dumps(plan))],
                statuses=state['statuses']+['reserved'],floor=state['floor']+1,previous=trusted)


def seal(state, trusted, receipts, asof, status):
    """Close latest reservation once. No return or p-value argument."""
    check(key(state)==trusted and state['statuses'][-1]=='reserved','not reserved')
    check(status in ('blocked','rejected','review_only'),'status')
    plan = state['locks'][-1]
    cutoff = stamp(asof)
    check(cutoff>stamp(plan['freeze']),'before freeze')
    if status=='review_only':
        check(cutoff>stamp(plan['sessions'][-1]['close']),'interim look')
        check(len(receipts)==len(plan['sessions']),'incomplete')
    else:
        check(not receipts,'retain partial evidence outside inference')
    used = set(state.get('used',[]))
    for row, rec in zip(plan['sessions'],receipts):
        check(set(rec)=={'session','plan','observed','receipt','subject'},'receipt fields')
        check(rec['plan']==key(plan) and rec['session']==key(row),'wrong lock')
        check(stamp(row['open'])<=stamp(rec['observed'])<=stamp(row['close']),'receipt time')
        for field in ('receipt','subject'):
            pin(rec[field])
            check(rec[field] not in used,'duplicate evidence')
            used.add(rec[field])
    return dict(state,statuses=state['statuses'][:-1]+[status],previous=trusted,used=sorted(used),
                watermark=asof,
                verified_days=0,capital=0,alpha_found=False,
                future_alpha_cap=str(prospective_cap(state['floor'])))
