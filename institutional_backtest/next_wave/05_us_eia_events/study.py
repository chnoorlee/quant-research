"""Historical, descriptive WPSR study. Run from this directory."""
import hashlib
import itertools
import json
import math
import re
import statistics as st
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

from fetch import CACHE

DATA = Path('../../sector_data_cache')
HOLIDAYS = {date(2024, m, d) for m,d in [(1,1), (1,15), (2,19), (3,29)]}
SESSIONS = [d for i in range(93) if (d := date(2024,1,1)+timedelta(i)).weekday()<5 and d not in HOLIDAYS]


def window(day):
    close, buy, sell = [d for d in SESSIONS if d > day][:3]
    return close, buy, sell


def parse(text, issue, week):
    text = ' '.join(text.split())
    for label, expected in [('Release Date:', issue), ('Data for Week Ended:', week)]:
        matches = re.findall(label + r' ([A-Za-z]+ \d+, \d{4})', text)
        if len(matches) != 1 or datetime.strptime(matches[0], '%B %d, %Y').date() != expected:
            raise ValueError((label, issue, matches))
    matches = re.findall(r'U\.S\. commercial crude oil inventories \(excluding those in the Strategic Petroleum Reserve\) (increased|decreased) by (\d+\.\d+) million barrels from the previous week', text)
    if len(matches)!=1 or not 0 < (issue-week).days < 8:
        raise ValueError((issue, matches))
    verb, amount = matches[0]
    return float(amount) * (-1 if verb=='decreased' else 1)


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError(path)


def events():
    sources = json.loads(Path('sources.json').read_text())
    sources.pop('index')
    index = (CACHE/'index').read_text(errors='ignore')
    if set(re.findall(r'/2024/(2024_0[123]_\d\d)/wpsr_',index)) != set(sources):
        raise ValueError('archive index mismatch')
    if len(sources)!=13:
        raise ValueError('Incomplete sample')
    rows = []
    for i, (key, info) in enumerate(sorted(sources.items())):
        verify(CACHE/key, info['sha256'])
        issue = datetime.strptime(key, '%Y_%m_%d').date()
        week = date(2023,12,29)+timedelta(7*i)
        text = subprocess.check_output(['pdftotext','-l','5',str(CACHE/key),'-'], text=True)
        delta = parse(text, issue, week)
        signal, enter, exit_day = window(issue)
        if rows and enter <= rows[-1]['exit']:
            raise ValueError('overlap')
        rows.append(dict(week=week, release=issue, change_mmbbl=delta,
                         close=signal, entry=enter, exit=exit_day))
    return rows


def prices():
    import pyarrow.parquet as pq
    manifest = json.loads((DATA/'manifest.json').read_text())
    for file in ('volume.parquet','open.parquet'):
        verify(DATA/file, manifest['cache_files'][file]['sha256'])
        data = pq.read_table(DATA/file, columns=['Date','XLE','SPY']).to_pylist()
        sample = [r for r in data if SESSIONS[0]<=r['Date'].date()<=SESSIONS[-1]]
        if [r['Date'].date() for r in sample]!=SESSIONS:
            raise ValueError('calendar mismatch')
        if any(not (r[s] and math.isfinite(r[s]) and r[s]>0) for r in sample for s in ('XLE','SPY')):
            raise ValueError('invalid open or volume')
    return {r['Date'].date():r for r in sample}


def metrics(legs, px, symbol, bps, days):
    # Multiplicative cost on each side, fractional holdings, open marks.
    fee = bps/10000
    entries, exits = {a for a,b in legs}, {b for a,b in legs}
    wealth = peak = 1.
    dd = 0.
    returns = []
    for a,b in zip(days,days[1:]):
        ratio = 1.
        if any(x<=a<y for x,y in legs):
            ratio = px[b][symbol]/px[a][symbol]
            if a in entries:
                ratio /= 1+fee
            if b in exits:
                ratio *= 1-fee
        returns.append(ratio-1)
        wealth *= ratio
        peak = max(peak,wealth)
        dd = min(dd,wealth/peak-1)
    sd = st.stdev(returns)
    return dict(net_pct=100*(wealth-1), max_dd_pct=100*dd, traded_sides=2*len(legs),
                daily_sharpe_ann=math.sqrt(252)*st.mean(returns)/sd if sd else None)


def study(rows, px):
    legs = [(r['entry'], r['exit']) for r in rows]
    draws = [i for i,r in enumerate(rows) if r['change_mmbbl']<0]
    chosen = [legs[i] for i in draws]
    start, stop = legs[0][0], legs[-1][1]
    days = [d for d in SESSIONS if start<=d<=stop]
    portfolios = dict(draw_xle=(chosen,'XLE'), draw_spy=(chosen,'SPY'),
                      all_xle=(legs,'XLE'), hold_xle=([(start,stop)],'XLE'))
    costs = {fee:{key:metrics(pos,px,sym,fee,days) for key,(pos,sym) in portfolios.items()}
             for fee in [0,10,25,50]}
    excess = [10000*(px[b]['XLE']/px[a]['XLE']-px[b]['SPY']/px[a]['SPY']) for a,b in legs]
    def gap(indices):
        return st.mean(excess[i] for i in indices)-st.mean(v for i,v in enumerate(excess) if i not in indices)
    contrast = gap(draws)
    null = [gap(g) for g in itertools.combinations(range(len(rows)),len(draws))]
    p = sum(v>=contrast-1e-10 for v in null)/len(null)
    net = costs[10]
    return dict(events=rows, draw_n=len(draws), intervals=len(days)-1, costs=costs,
                excess_gap_bps=contrast, permutations=len(null), one_sided_p=p,
                bonferroni_min_43=min(1,43*p), direction_rejected=contrast<=0,
                economic_rejected=any(net['draw_xle']['net_pct']<=net[k]['net_pct']
                                      for k in ('draw_spy','all_xle')))


if __name__=='__main__':
    result = study(events(),prices())
    Path('result.json').write_text(json.dumps(result,default=str,indent=2,allow_nan=False)+'\n')
    print({k:v for k,v in result.items() if k not in ('costs','events')})
    for fee,grid in result['costs'].items():
        print(fee, [tuple(round(x,4) for x in m.values()) for m in grid.values()])
