"""Frozen offline evidence review. Never treats acceptance as proof of dissemination."""
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from audit import review
from collect import BASE, ISSUERS
from event_clock import DAYS, BEGIN, END, bell, align, candidates, match

PINS = {
    'sec_facts.json':'19a3d9443ef85d4da3e8c5b8890335096f76870760330c9df817a7ba0752dcdc',
    'archive.json':'e98ec8bab370a9214e525ed409cb50bdd8f350cdb2730068c01236a39156c8fe',
    'preregistration.json':'894df071cbe92495c8537369812755cf7cf115d17eb04f455c83219ca1d8da1c',
}


def frozen(folder=BASE):
    contents = {}
    for name,digest in PINS.items():
        data = (folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('snapshot drift: '+name)
        contents[name] = json.loads(data)
    return contents['sec_facts.json'],contents['archive.json']


def planning(sessions, hold=10, dates=40, components=20):
    """A new component needs a gap >= hold. All other gaps need >=1."""
    if not all(type(v) is int and v>0 for v in (sessions,hold,dates,components)):
        raise ValueError('positive integers required')
    minimum = max(dates,components)+(components-1)*(hold-1)
    return dict(signal_sessions=sessions,component_ceiling=1+(sessions-1)//hold,
                minimum_sessions_for_joint_gates=minimum,
                length_sufficient=sessions>=minimum)


def peer_prefix(rows,i,name):
    # Independent interval arithmetic. No filtering by future peer filings.
    # To be inside the exclusion window a row must be ready by close i,
    # but cannot already be ready by close i-11.
    def known(row,day):
        return (row[2] <= DAYS[day].isoformat() and
                datetime.fromisoformat(row[3]) <= bell(day)-timedelta(hours=1))
    return sorted(n for n in rows if n!=name and not any(
        known(row,i) and not known(row,i-11) for row in rows[n]['records']))


def contamination(matched,any8,cutoff):
    yes = unknown = total = 0
    for i,_,_,peers in matched:
        for p in peers:
            total += 1
            if any(i<j<=min(cutoff,i+10) for j in any8[p]):
                yes += 1
            elif i+10>cutoff:
                unknown += 1
    return dict(slots=total,unknown=unknown,identified_count=None if unknown else yes,
                count_bounds=[yes,yes+unknown])


def recheck():
    bounds = planning(END-BEGIN+1)
    rows,checks = frozen()
    if set(rows)!=set(ISSUERS) or any(r.get('error') or not r['identity'] for r in rows.values()):
        raise ValueError('incomplete identity panel')
    result = review(rows,checks)
    proxy = result['proxy']
    signals,any8 = candidates(rows,ISSUERS)
    matched,_,_ = match(signals,any8)
    prefix_count = 0
    for i,_,acc,name,_ in signals:
        if i<BEGIN:
            continue
        peers = peer_prefix(rows,i,name)
        if peers != proxy['events'][acc]['peers']:
            raise ValueError('future influence or inconsistent membership')
        prefix_count += 1
    blocked = 0
    for rec in rows.values():
        for row in rec['records']:
            try:
                align(row)
            except ValueError as exc:
                if str(exc)!='first publication and receipt required':
                    raise
                blocked += 1
    if blocked != result['quality']['records']:
        raise ValueError('unexpected timing fallback')
    del proxy['peer_signals_before_exit_observed'],proxy['censored_peer_slots']
    proxy['future_peer_disclosures'] = contamination(matched,any8,END)
    result.update(planning=bounds,verified_matched_dates=None,strict_clock_blocks=blocked,
                  prefix_checks=prefix_count,failed_proxy_minima={
                      key:[proxy[key],limit] for key,limit in
                      [('matched_dates',40),('matched_issuers',12),('components',20)]
                      if proxy[key]<limit})
    return result


if __name__=='__main__':
    if sys.argv[1:]==['--plan']:
        print(json.dumps(planning(END-BEGIN+1)))
    elif sys.argv[1:]==['--verify']:
        if recheck()!=json.loads((BASE/'after.json').read_text()):
            raise SystemExit('replay mismatch')
        print('Replay matches. Performance remains BLOCKED.')
    elif len(sys.argv)==2 and not sys.argv[1].startswith('-'):
        output = recheck()
        with Path(sys.argv[1]).open('x') as stream:
            json.dump(output,stream,indent=2)
    else:
        raise SystemExit('use --plan, --verify, or a new JSON path')
