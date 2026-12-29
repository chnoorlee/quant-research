"""Annual, exploratory, long-only open-to-open diagnostic."""
import json
import math
from pathlib import Path
import pandas as pd
from filings import DAY, CIK

CACHE = Path('../../data_cache')
COSTS = [0, 10, 25, 50]


def asof(rows, close):
    valid = [r for r in rows if r['cutoff'] < close and
             0 <= (DAY(close)-DAY(r['end'])).days <= 550]
    return max(valid, key=lambda r: r['end'], default=None)


def simulate(years, strategy, bps):
    rate = bps / 10000
    drift = pd.Series(dtype=float)
    out = []
    for i, item in enumerate(years):
        ids = item[strategy]
        target = pd.Series(1 / len(ids), index=ids)
        traded = target.sub(drift, fill_value=0).abs().sum()
        end = target * item['gross'].loc[ids]
        drift = end / end.sum()
        sell = i == len(years)-1 or years[i+1]['year'] != item['year']+1
        net = (1-rate*traded)*end.sum()*(1-rate*sell)-1
        if sell:
            drift = pd.Series(dtype=float)
        out.append((net, traded+sell))
    return pd.DataFrame(out, columns=['net','L1'], index=[i['year'] for i in years])


def metrics(frame):
    r = frame.net
    nav = (1+r).cumprod()
    return dict(n=len(r), mean=r.mean(), compounded=nav.iloc[-1]-1,
                annual_sharpe_rf0=r.mean()/r.std() if r.std()>0 else None,
                annual_boundary_dd=(nav/nav.cummax().clip(lower=1)-1).min(),
                mean_L1=frame.L1.mean())


def nw1(series):
    """Bartlett lag-1 HAC SE for a sample mean, descriptive only."""
    n = len(series)
    if n < 5:
        return None
    x = series - series.mean()
    return math.sqrt((x*x).sum() + (x*x.shift()).sum()) / n


def run(panel):
    calendar = pd.read_parquet(CACHE/'benchmark.parquet').SPY.dropna().index
    op, vol = (pd.read_parquet(CACHE/(k+'.parquet')) for k in ('open','volume'))
    years, coverage = [], []
    for year in range(2013, 2026):
        june = calendar[(calendar.year == year) & (calendar.month == 6)][-1]
        start, stop = [calendar[(calendar.year == y) & (calendar.month == 7)][0]
                       for y in [year, year+1]]
        assert calendar[calendar.get_loc(june)+1] == start
        known = {s: asof(panel.get(s, []), str(june.date())) for s in CIK}
        scores = pd.Series({s:r['score'] for s,r in known.items() if r}, dtype=float)
        row = dict(year=year, n=len(scores), close=str(june.date()), entry=str(start.date()),
                   exit=str(stop.date()), accessions={s:r['accession'] for s,r in known.items() if r})
        coverage.append(row)
        if len(scores)<6:
            row['skip'] = 'coverage'
            continue
        if not all(data.loc[[start,stop], scores.index].map(
                lambda x: math.isfinite(x) and x>0).all().all() for data in [op, vol]):
            row['skip'] = 'open_or_volume'
            continue
        gross = op.loc[stop,scores.index]/op.loc[start,scores.index]
        ranked = scores.sort_index().sort_values(ascending=False, kind='stable')
        ic = scores.rank().corr(gross.rank())
        row['ic'] = float(ic) if math.isfinite(ic) else None
        years.append(dict(year=year, gross=gross, top=ranked.index[:math.ceil(len(scores)/3)],
                          eligible=scores.index))
    report = dict(coverage=coverage, splits={})
    if not years:
        return report, 'insufficient_data'
    results = {b: [simulate(years,k,b) for k in ['top','eligible']] for b in COSTS}
    for item in coverage:
        y = item['year']
        if 'skip' not in item:
            item['net10_top'], item['net10_eligible'] = [x.loc[y,'net'] for x in results[10]]
    passed = True
    for name, lo, hi in [('development',2013,2019),('validation',2020,2022),
                         ('confirmation',2023,2025),('all',2013,2025)]:
        ics = pd.Series([v['ic'] for v in coverage if lo<=v['year']<=hi and v.get('ic') is not None],
                        dtype=float)
        if ics.empty:
            passed = False
            continue
        delta = (results[10][0].net-results[10][1].net).loc[lo:hi]
        block = dict(ic_mean=ics.mean(), ic_se_nw1=nw1(ics), excess10_se_nw1=nw1(delta), n_ic=len(ics), excess10_mean=delta.mean(),
                     excess10_se_iid=delta.sem() if len(delta)>1 else None, costs={})
        report['splits'][name] = block
        passed &= bool(ics.mean()>0 and delta.mean()>0 and len(ics)==hi-lo+1)
        for b, frames in results.items():
            block['costs'][b] = {k:metrics(f.loc[lo:hi]) for k,f in zip(['top','eligible'],frames)}
    return report, ('insufficient_data' if len(years)<13 else
                    'historical_exploratory' if passed else 'rejected')


if __name__ == '__main__':
    panel = json.loads(Path('.scores.json').read_text())
    report, status = run(panel)
    report['counts'] = {s:len(rows) for s,rows in panel.items()}
    report['accepted_matched'] = sum(bool(r['accepted']) for rows in panel.values() for r in rows)
    ledger = [dict(candidate_id=json.loads(Path('preregistration.json').read_text())['candidate_id'],
                   status=status, research_only=True, alpha_found=False, historical_survivor=False,
                   results='results.json', attempt=1, splits={k:{i:j for i,j in v.items() if i!='costs'}
                                                            for k,v in report['splits'].items()})]
    for name,obj in [('results',report),('candidate_ledger',ledger)]:
        Path(name+'.json').write_text(json.dumps(obj, indent=2, allow_nan=False)+'\n')
    print(json.dumps(ledger, indent=2))
