"""Fixed-rule historical replication. Run from the worker directory."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import acquire as a

spec = importlib.util.spec_from_file_location('wave9_sec', a.OLD/'study.py')
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
D = a.DAYS


def build(rows, groups, begin, end):
    pairs = {}
    overlaps = unmatched = events = 0
    for sector, names in groups.items():
        for name in names:
            r = rows[name]
            last = -10
            if not set(r['events']).issubset(r['any8']):
                raise ValueError('event missing from exclusion set')
            for i in sorted(r['events']):
                inside = begin <= i < end
                events += int(inside)
                if i-last < 5:
                    overlaps += int(inside)
                    continue
                last = i
                if inside:
                    controls = [p for p in names if p != name and
                                not any(i-5 <= j <= i for j in rows[p]['any8'])]
                    if controls:
                        pairs.setdefault(i, []).append((name, controls, sector))
                    else:
                        unmatched += 1
    # Measure future contamination after membership is fixed.
    slots = [(i,p) for i,v in pairs.items() for _,ps,_ in v for p in ps]
    dates = sorted(pairs)
    stats = dict(events=events, same_name_overlaps=overlaps, unmatched=unmatched,
                 dates=len(dates), controls=len(slots),
                 subsequent_peer_signals=sum(any(i < j <= i+5 and j < end for j in rows[p]['any8'])
                                             for i,p in slots),
                 overlap_pairs=sum(0 < j-i < 5 for i in dates for j in dates),
                 components=sum(k==0 or i-dates[k-1]>=5 for k,i in enumerate(dates)))
    return pairs, stats


def audit(rows):
    names = a.OLD_DATA['result']['covered']
    if not all('events' in rows.get(n,{}) for n in names):
        return {'status':'blocked'}
    pairs, stats = build(rows, {'XLK':names}, D.searchsorted('2023'), D.searchsorted('2026'))
    prior = old.match(D, {n:(set(rows[n]['any8']),rows[n]['events']) for n in names})[0]
    stats.update(identical_inputs=sum(rows[n]['sha256']==a.OLD_DATA['sources'][n]['sha256'] for n in names),
                 duplicates=sum(rows[n]['duplicates'] for n in names),
                 same_matching=prior=={i:([n for n,_,_ in v],v[0][1]) for i,v in pairs.items()})
    return stats


def check(rows):
    missing = {}
    for n in a.NEW_IDS:
        row = rows.get(n,{})
        if 'events' not in row:
            missing[n] = row.get('error','absent')
            continue
        quarters = {D[i].quarter for i in row['events'] if D[i].year==2026}
        if not {1,2} <= quarters:
            missing[n] = sorted({1,2}-quarters)
    return missing


def market(meta):
    frames = {'open':[], 'volume':[]}
    for cache,names in [('data_cache',list(a.NEW_IDS)), ('sector_data_cache',[*a.GROUPS,'SPY'])]:
        folder = a.ROOT.parents[1]/cache
        rec = meta[cache] = {'downloaded':json.loads((folder/'manifest.json').read_text())['downloaded_at_utc']}
        for key, parts in frames.items():
            file = folder/(key+'.parquet')
            rec[key] = old.digest(file.read_bytes())
            df = pd.read_parquet(file,columns=names,filters=[
                ('Date','>=',pd.Timestamp('2026-01-01')),('Date','<=',D[-1])])
            if not df.index.equals(D[D.year==2026]):
                raise ValueError('market calendar mismatch')
            parts.append(df)
    return [pd.concat(parts,axis=1) for parts in frames.values()]


def returns(op, vol, i, name, peers, sector):
    at = D[[i+1,i+6]]
    cols = [name,*peers,sector,'SPY']
    for frame in (op, vol):
        values = frame.loc[at,cols].to_numpy()
        if not (np.isfinite(values) & (values>0)).all():
            raise ValueError('unusable endpoint')
    r = op.loc[at[1],cols]/op.loc[at[0],cols]-1
    return [r[name],r[peers].mean(),r[sector],r.SPY]


def run(rows):
    out = dict(prior=audit(rows), missing=check(rows), status='blocked',alpha_found=False)
    if out['missing']:
        return out
    pairs,out['coverage'] = build(rows,a.GROUPS,D.searchsorted('2026'),D.searchsorted('2026-07'))
    if not pairs:
        return out
    out['market'] = {}
    op,vol = market(out['market'])
    frame = pd.DataFrame({i:np.mean([returns(op,vol,i,*event) for event in v],axis=0)
                          for i,v in pairs.items()},index=['event','peer','sector','SPY']).T.sort_index()
    x = frame.event-frame.peer
    out.update(gross=frame.mean().to_dict(),net_bp={str(b):x.mean()*1e4-2*b for b in [0,5,10,25,50]})
    hac = old.infer(x-.002) if len(frame)>1 else None
    if hac:
        hac.pop('bonf43')
        hac['bonf49'] = min(1,49*hac['p'])
    out['hac'] = hac
    out['status'] = ('rejected' if len(x)<30 or x.mean()<=.002 or hac['bonf49']>=.05
                     else 'historical_only')
    return out


if __name__ == '__main__':
    result = run(json.loads(Path(sys.argv[1]).read_text()))
    print(result)
    with open(sys.argv[2],'x') as f:
        json.dump(result,f,indent=2,allow_nan=False)
