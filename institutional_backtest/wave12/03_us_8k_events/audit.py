"""Replay frozen public metadata. Deliberately no price or position interface."""
import hashlib
import json
from pathlib import Path
from collect import BASE, ISSUERS, PLAN
from event_clock import BEGIN, END, DAYS, candidates, match, align


def proxy_summary(rows):
    signals,any8 = candidates(rows,ISSUERS)
    matched,overlaps,unmatched = match(signals,any8)
    decisions = {}
    for i,_,acc,name,row in signals:
        if i < BEGIN:
            continue
        peers = sorted(n for n,seen in any8.items()
                       if n!=name and seen.isdisjoint(range(i-10,i+1)))
        decisions[acc] = dict(issuer=name,accepted=row[3],items=row[4],
                              signal=str(DAYS[i]),entry=str(DAYS[i+1]),exit=str(DAYS[i+11]),
                              peers=peers,matched=any(x[2]==acc for x in matched))
    dates = sorted({x[0] for x in matched})
    slots = [(i,n) for i,_,_,peers in matched for n in peers]
    return dict(proxy_only=True,events=decisions,overlaps=overlaps,unmatched=unmatched,
                matched_dates=len(dates),matched_issuers=len({x[1] for x in matched}),
                components=sum(j==0 or i-dates[j-1]>=10 for j,i in enumerate(dates)),
                peer_slots=len(slots),peer_signals_before_exit_observed=sum(
                    not any8[n].isdisjoint(range(i+1,i+11)) for i,n in slots),
                censored_peer_slots=sum(i+10>END for i,_ in slots))


def data_quality(rows,checks,summary):
    missing = [n for n in ISSUERS if n not in rows or rows[n].get('identity') is not True
               or rows[n].get('error') or rows[n]['first']>'2026-06-01'
               or rows[n]['last']<'2026-12-15']
    required = {'accession','form','item','accepted_matches','filing_date'}
    verified = sum(set(checks.get(acc,{}).get('checks',{}))==required and
                   all(x is True for x in checks[acc]['checks'].values())
                   for acc in summary['events'])
    return dict(issuers_requested=len(ISSUERS),identities=sum(r.get('identity') is True for r in rows.values()),
                coverage_failed=missing,archive_index_matches=verified,verified_public_and_receipt=0,
                records=sum(len(v.get('records',[])) for v in rows.values()),
                amendments=sum(r[1]=='8-K/A' for v in rows.values() for r in v.get('records',[])),
                duplicates=sum(v.get('duplicates',0) for v in rows.values()))


def market_scope():
    # Read coverage declaration only, never old prices.
    p = BASE.parents[1]/'data_cache'/'manifest.json'
    meta = json.loads(p.read_text())
    return dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),end=meta['actual_end'],
                covered=sorted(set(ISSUERS).intersection(meta['included_symbols'])))


def review(rows,checks):
    summary = proxy_summary(rows)
    return dict(id=PLAN['id'],status='BLOCKED',performance=None,alpha_found=False,
                proxy=summary,quality=data_quality(rows,checks,summary),price_manifest=market_scope(),
                missing=['point_in_time_universe_and_delistings','original_publication_receipt_pair',
                         'verified_original_bytes','authorized_independent_prices',
                         'corporate_actions_halts_auction_fills'])


if __name__=='__main__':
    import sys
    out = review(json.loads((BASE/'sec_facts.json').read_text()),json.loads((BASE/'archive.json').read_text()))
    with open(sys.argv[1],'x') as stream:
        json.dump(out,stream,indent=2)
