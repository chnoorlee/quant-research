"""Frozen historical diagnostic. No orders or symbol-level exports."""
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
import math
import json
from hashlib import sha256

import numpy as np
import pandas as pd
from fetch import ROOT, PRIVATE, DATA, URL, schedule

SPEC = json.loads((ROOT / 'preregistration.json').read_text())
NAMES = SPEC['universe']
HEADER = 'Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market'


def parse(raw, key):
    lines = raw.decode('ascii').strip().splitlines()
    if len(lines) < 2 or lines[0] != HEADER or int(lines[-1]) != len(lines)-2:
        raise ValueError('layout_or_count')
    scores = {}
    for line in lines[1:-1]:
        day, symbol, short, exempt, total, market = line.split('|')
        if day != key:
            raise ValueError('date')
        if symbol not in NAMES:
            continue
        if symbol in scores:
            raise ValueError('duplicate')
        s, e, v = map(int, (short, exempt, total))
        if not market or not (0 <= e <= s <= v and v > 0):
            raise ValueError('volume')
        scores[symbol] = s/v
    return scores


def timely(modified, day):
    if not modified:
        return False
    try:
        stamp = parsedate_to_datetime(modified)
        if stamp.tzinfo is None:
            return False
        et = stamp.astimezone(ZoneInfo('America/New_York'))
        return et.date() == day.date() and et.time().isoformat() <= '18:00:00'
    except (ValueError, TypeError, OverflowError):
        return False


def observe(day, entry):
    key = day.strftime('%Y%m%d')
    path = PRIVATE / key
    meta = json.loads(path.with_suffix('.json').read_text())
    meta.update(signal=key, entry=str(entry.date()), matched=0, reason='download')
    if meta['http'] != '200' or meta['curl']:
        return meta, None
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != meta['sha256']:
        raise RuntimeError('changed snapshot')
    try:
        scores = parse(raw, key)
    except ValueError as err:
        meta['reason'] = str(err) if str(err) in ('duplicate','date','volume','layout_or_count') else 'parse'
        return meta, None
    meta['matched'] = len(scores)
    if len(scores) != len(NAMES):
        meta['reason'] = 'incomplete'
    elif not timely(meta['modified'], day):
        meta['reason'] = 'timestamp'
    else:
        meta['reason'] = 'ok'
        return meta, pd.Series(scores).reindex(NAMES)
    return meta, None


def target(score):
    weights = pd.Series(0., index=NAMES)
    if score is not None:
        weights.loc[score.sort_index().nlargest(3).index] = 1/3
    return weights


def simulate(prices, weights, bp):
    # Dollar trades as a fraction of pre-trade NAV. Costs reduce investable NAV.
    wealth = 1.
    drift = np.zeros(len(NAMES))
    turnover = 0.
    marks = [wealth]
    monthly = []
    for start, end, w in weights:
        path = prices.loc[start:end].to_numpy()
        before = wealth
        fee = 0.
        for _ in range(10):
            trade = np.abs(w*(1-fee)-drift).sum()
            fee = trade*bp/10000
        turnover += trade
        marked = path/path[0]*w
        gross = 1-w.sum()+marked.sum(axis=1)
        marks.extend(before*(1-fee)*gross)
        wealth = marks[-1]
        drift = marked[-1]/gross[-1]
        monthly.append(wealth/before-1)
    turnover += drift.sum()
    wealth *= 1-drift.sum()*bp/10000
    marks.append(wealth)
    monthly[-1] = (1+monthly[-1])*(1-drift.sum()*bp/10000)-1
    sd = np.std(monthly, ddof=1)
    return dict(net=float(wealth-1), turnover=float(turnover),
                max_drawdown=float(1-min(np.array(marks)/np.maximum.accumulate(marks))),
                sharpe=float(math.sqrt(12)*np.mean(monthly)/sd) if sd > 0 else None)


def ic_stats(values):
    x = np.array(values, dtype=float)
    valid = np.isfinite(x)
    n = int(valid.sum())
    if n < 5:
        return dict(n=n)
    mean = x[valid].mean()
    residual = np.where(valid, x-mean, 0.)
    var = residual @ residual
    for lag in range(1, 4):
        var += 2*(1-lag/4)*(residual[lag:] @ residual[:-lag])
    se = math.sqrt(max(0., var))/n
    return dict(n=n, mean=float(mean), nw_se=se, nw_t=float(mean/se) if se else None)


def segment(prices, dates, scores):
    portfolio, benchmark, ic = [], [], []
    for j, score in enumerate(scores):
        a, b = dates[j:j+2]
        portfolio.append((a,b,target(score).to_numpy()))
        benchmark.append((a,b,np.full(len(NAMES),1/len(NAMES))))
        y = prices.loc[b]/prices.loc[a]-1
        ic.append(score.rank().corr(y.rank()) if score is not None else np.nan)
    result = dict(months=len(scores), usable=sum(x is not None for x in scores), rank_ic=ic_stats(ic))
    for name, strategy in [('candidate',portfolio),('equal',benchmark)]:
        result[name] = {str(bp):simulate(prices,strategy,bp) for bp in (0,10,25,50)}
    base = result['candidate']['10']
    stress = result['candidate']['25']
    result['failed_checks'] = [name for name, passed in {
        'coverage':result['usable'] >= .9*len(scores),
        'sharpe':base['sharpe'] is not None and base['sharpe'] >= .5,
        'relative':base['net'] > result['equal']['10']['net'],
        'stress':stress['sharpe'] is not None and stress['sharpe'] >= 0,
        'drawdown':base['max_drawdown'] <= .25}.items() if not passed]
    return result


def main():
    calendar = schedule()
    dates = [b for _,b in calendar]
    audit, scores = zip(*(observe(*item) for item in calendar[:-1]))
    prices = pd.read_parquet(DATA/'open.parquet')[NAMES].loc[dates[0]:dates[-1]]
    volume = pd.read_parquet(DATA/'volume.parquet').loc[dates,NAMES]
    for frame in (prices, volume):
        if not (np.isfinite(frame) & (frame > 0)).all().all():
            raise ValueError('execution blocked')
    results = dict(development=segment(prices,dates[:49],scores[:48]),
                   veto=segment(prices,dates[48:],scores[48:]))
    for name, data in [('audit',audit), ('results',results)]:
        (ROOT/(name+'.json')).write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    print({k:(v['usable'],v['failed_checks']) for k,v in results.items()})


if __name__ == '__main__':
    main()
