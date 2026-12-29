"""Local monthly reconciliation only. No database, network or trading interface."""
import csv
import hashlib
import json
import os
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

HEAD = {
    'market': 'permno permco asof tape ret',
    'events': 'permno asof kind dlret proof',
    'links': 'permno permco gvkey start end linktype linkprim known proof',
    'facts': 'gvkey period accession version form filed accepted known usd_cfo usd_ni usd_assets proof',
}
OUT = 'permno permco gvkey asof total_return accession period usd_cfo usd_ni usd_assets'.split()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def stamp(s):
    check(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})',s)
          and 'T00:00:00' not in s,'placeholder_clock')
    dt = datetime.fromisoformat(s.replace('Z', '+00:00'))
    check(dt.tzinfo is not None, 'timezone')
    return dt.astimezone(timezone.utc)


def day(s):
    d = date.fromisoformat(s)
    check(d.isoformat() == s, 'date')
    return d


def num(s):
    x = Decimal(s)
    check(x.is_finite() and abs(x)<Decimal('1e30'), 'numeric')
    return x


def validate(table, r):
    for k in ('permno','permco'):
        if k in r:
            check(re.fullmatch('[1-9][0-9]*',r[k]),'identifier')
    if 'gvkey' in r:
        check(re.fullmatch('[0-9]{6}',r['gvkey']) and r['gvkey']!='000000','gvkey')
    if 'proof' in r:
        check(re.fullmatch('[0-9a-f]{64}',r['proof']), 'proof')
    if 'asof' in r:
        day(r['asof'])
    if table=='market':
        check(r['tape'] in ('CIZ','LEGACY'),'tape')
        check(num(r['ret'])>=-1,'return')
    elif table=='events':
        check(r['kind'] in ('NONE','CASH','SWAP','UNKNOWN'),'event')
        if r['dlret']:
            check(num(r['dlret'])>=-1,'dlret')
    elif table=='links':
        check(not r['end'] or day(r['end'])>=day(r['start']),'interval')
        day(r['start'])
        stamp(r['known'])
        check(r['linktype'] in ('LC','LU') and r['linkprim'] in ('P','C'),'link_policy')
    else:
        check(r['version'] in ('ORIGINAL','AMENDMENT'),'version')
        check(re.fullmatch('[0-9]{10}-[0-9]{2}-[0-9]{6}',r['accession']),'accession')
        check(day(r['period'])<=day(r['filed']) and stamp(r['accepted'])<=stamp(r['known']),'chronology')
        check(r['form']==('10-K' if r['version']=='ORIGINAL' else '10-K/A'),'form_version')
        check(day(r['period']) <= stamp(r['accepted']).date(), 'premature_acceptance')
        if r['version']=='ORIGINAL':
            num(r['usd_cfo'])
            num(r['usd_ni'])
            check(num(r['usd_assets'])>0,'assets')


def total(m,e):
    check(e['kind'] in ('NONE','CASH'),'unresolved_exit')
    ret = num(m['ret'])
    if m['tape']=='CIZ' or e['kind']=='NONE':
        check(not e['dlret'],'unexpected_dlret')
        return ret
    check(e['dlret'],'missing_dlret')
    return (1+ret)*(1+num(e['dlret']))-1


def join(m,events,links,facts):
    d = day(m['asof'])
    check(len(events)==1,'event_count')
    check(events[0]['asof']==m['asof'],'event_date')
    ret = total(m,events[0])
    active = [r for r in links if day(r['start'])<=d and
              (not r['end'] or d<=day(r['end'])) and stamp(r['known']).date()<d]
    check(len(active)==1,'link_count')
    link = active[0]
    check(link['permco']==m['permco'],'company_change')
    visible = [r for r in facts.get(link['gvkey'],[]) if
               max(day(r['filed']), stamp(r['accepted']).date(),stamp(r['known']).date())<d
               and 0<=(d-day(r['period'])).days<=550]
    check(visible,'no_visible_original')
    latest = max(r['period'] for r in visible)
    records = [r for r in visible if r['period']==latest]
    check(len(records)==1 and records[0]['version']=='ORIGINAL','vintage_conflict')
    return {**m, **records[0], 'total_return':str(ret)}


def digest(path):
    with path.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda:f.read(1048576),b''):
            h.update(chunk)
        return h.hexdigest()


def _run(src,dst):
    dst.mkdir(mode=0o700,exist_ok=False)
    errors, hashes, counts, data = [], {}, {}, {}
    verified = set()
    for t, spec in HEAD.items():
        p = src/(t+'.csv')
        rows = data[t] = []
        counts[t] = 0
        try:
            hashes[t] = digest(p)
            with p.open(encoding='utf-8-sig',newline='') as f:
                reader = csv.reader(f,strict=True)
                header = next(reader,[])
                ok = header==spec.split()
                if not ok:
                    errors.append((t,1,'schema'))
                for i,line in enumerate(reader,2):
                    counts[t]+=1
                    try:
                        check(ok and len(line)==len(header),'shape')
                        r = dict(zip(header,(s.strip() for s in line)))
                        validate(t,r)
                        if 'proof' in r and r['proof'] not in verified:
                            proof = src/'proofs'/r['proof']
                            try:
                                check(not proof.is_symlink() and proof.is_file() and
                                      proof.stat().st_size>0 and digest(proof)==r['proof'],'proof_hash')
                            except OSError:
                                raise ValueError('proof_io') from None
                            verified.add(r['proof'])
                        rows.append((i,r))
                    except (ValueError,InvalidOperation,OverflowError) as exc:
                        msg = str(exc)
                        errors.append((t,i,msg if re.fullmatch('[a-z_]+',msg) else 'parse'))
            check(hashes[t]==digest(p),'changed_input')
            check(counts[t]>0,'empty')
        except (OSError,UnicodeError,csv.Error,ValueError):
            errors.append((t,0,'unreadable_or_empty_or_changed'))
    events,links,facts = (defaultdict(list) for _ in range(3))
    for _,r in data['links']:
        links[r['permno']].append(r)
    for _,r in data['facts']:
        facts[r['gvkey']].append(r)
    def key(r):
        return r['permno'],r['asof'][:7]
    for _,r in data['events']:
        events[key(r)].append(r)
    terminal = {}
    for _,r in data['events']:
        if r['kind'] == 'CASH':
            sid = r['permno']
            terminal[sid] = min(terminal.get(sid,r['asof']),r['asof'])
    market = defaultdict(list)
    for i,r in data['market']:
        market[key(r)].append((i,r))
    for i,r in data['events']:
        if key(r) not in market:
            errors.append(('events',i,'orphan_event'))
    tapes = {r['tape'] for _,r in data['market']}
    accepted = []
    for k,items in market.items():
        for i,m in items:
            try:
                check(m['asof'][:7] <= terminal.get(m['permno'],m['asof'])[:7],'post_terminal')
                check(len(tapes)==1,'mixed_tapes')
                check(len(items)==1,'duplicate_market')
                accepted.append(join(m,events[k],links[m['permno']],facts))
            except ValueError as exc:
                errors.append(('market',i,str(exc)))
    with (dst/'rejects.csv').open('w',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['table','record','reason'])
        writer.writerows(errors)
    if not errors:
        with (dst/'panel.csv').open('w',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=OUT,extrasaction='ignore')
            writer.writeheader()
            writer.writerows(accepted)
    receipt = dict(proofs=sorted(verified),inputs=hashes,records=counts,rejections=len(errors),
                   written=0 if errors else len(accepted),blocked=bool(errors),
                   outputs={p.name:digest(p) for p in dst.glob('*.csv')},
                   code=digest(Path(__file__)),trusted_time=False)
    (dst/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    return receipt


def _verify(src,dst):
    import tempfile
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        replay = _run(src,Path(tmp)/'replay')
        prior = json.loads((dst/'receipt.json').read_text())
        return replay==prior and {p.name:digest(p) for p in dst.glob('*.csv')}==prior['outputs']


if __name__=='__main__':
    raise SystemExit(2)  # Use the signed local gate in 10_integration.
