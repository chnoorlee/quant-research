"""Offline audit. Writes nothing except stdout."""
import io
import json
import runpy
import subprocess
from pathlib import Path
from unittest.mock import patch
from itertools import combinations
import exchange_calendars as xc
import numpy as np
import pandas as pd
from pit import digest, verified

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = json.loads((HERE / 'preregistration.json').read_bytes())['base']


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pinned(path):
    key = BASE + ':institutional_backtest/' + path.relative_to(ROOT).as_posix()
    ref = subprocess.check_output(['git', 'show', key], cwd=ROOT)
    return verified(path, digest(ref))


def history():
    ledger = json.loads(pinned(ROOT / 'results/research_ledger.json'))
    script = ROOT / 'src/institutional_backtest/research_ledger.py'
    pinned(script)
    # Original builder writes two reports. Suppress both in memory.
    with patch.object(Path, 'write_text') as writes:
        rebuilt = runpy.run_path(str(script))['build_research_ledger'](ROOT)
        require(writes.call_count == 2 and rebuilt == ledger, 'ledger drift')
    groups = {}
    for batch in ledger['batches']:
        report, = (ROOT / 'results').glob('*/' + batch['report'])
        rows = json.loads(verified(report, batch['report_sha256']))['candidate_scorecard']
        ids = [r['candidate'] for r in rows]
        if batch['config'] == 'extension_config.yaml':
            ids.remove('baseline_weekly_maxir')
        require(len(set(ids)) == len(ids) == batch['candidate_trials'], 'scorecard')
        groups[batch['name']] = ids
    return dict(ids=groups, **{k: ledger[k] for k in (
        'status', 'global_nonbaseline_trial_count', 'historical_survivor_count',
        'live_ready_count', 'acceptance_contract')})


def cache(folder, sessions):
    raw = pinned(folder / 'manifest.json')
    m = json.loads(raw)
    frames = {}
    for name in ('open', 'high', 'low', 'close', 'volume', 'benchmark'):
        file = name + '.parquet'
        spec = m['cache_files'][file]
        data = verified(folder / file, spec['sha256'])
        require(len(data) == spec['bytes'], file)
        frames[name] = pd.read_parquet(io.BytesIO(data))
    close = frames['close']
    idx = close.index
    require(isinstance(idx, pd.DatetimeIndex) and idx.tz is None and idx.is_unique
            and idx.is_monotonic_increasing and idx.equals(idx.normalize())
            and not idx.hasnans and close.columns.is_unique, 'invalid axes')
    require((len(idx), str(idx[0].date()), str(idx[-1].date()), list(close)) ==
            (m['bars'], m['actual_start'], m['actual_end'], m['included_symbols']), 'metadata')
    requested = m['requested_symbols']
    require(len(set(requested)) == len(requested) and
            [s for s in requested if s not in m['dropped_symbols']] == list(close)
            and sorted(set(requested)-set(close)) == sorted(m['dropped_symbols']), 'membership')
    for name, frame in frames.items():
        cols = ['SPY'] if name == 'benchmark' else list(close)
        require(frame.index.equals(idx) and list(frame) == cols and
                np.isfinite(frame.to_numpy()).all(), name)
        require((frame >= 0 if name == 'volume' else frame > 0).all().all(), name)
    spy = frames['benchmark']['SPY']
    require(m['benchmark'] == 'SPY' and ('SPY' not in close or spy.equals(close.SPY)), 'SPY')
    tol = close * 1e-10 + 1e-12
    require(((frames['high']+tol >= np.maximum(frames['open'], close)) &
             (frames['low']-tol <= np.minimum(frames['open'], close))).all().all(), 'range')
    expected = sessions[(sessions >= m['requested_start']) & (sessions < m['requested_end_exclusive'])]
    gap = expected[expected >= idx[0]].difference(idx)
    extra = idx.difference(expected)
    record = {k: m[k] for k in ('downloaded_at_utc','actual_start','actual_end','bars',
                                'adjustment','dropped_symbols','requested_start')}
    record.update(manifest_sha256=digest(raw), assets=len(close.columns), spy_in_pool='SPY' in close,
                  zero_volume=int((frames['volume']==0).sum().sum()),
                  zero_volume_keys=[[str(t.date()), s] for t,s in frames["volume"].where(frames["volume"] == 0).stack().index],
                  omitted_prefix=int((expected < idx[0]).sum()),
                  gaps=gap.strftime('%Y-%m-%d').tolist(), extra=extra.strftime('%Y-%m-%d').tolist())
    if not len(gap) and not len(extra):
        r = spy.pct_change(fill_method=None).dropna()
        record.update(n_returns=len(r), spy_ann_sd=float(r.std()*np.sqrt(252)),
                      spy_drawdown=float((spy/spy.cummax()-1).min()))
    return record, spy


def audit():
    sessions = xc.get_calendar('XNYS', start='1998-01-01', end='2026-12-31').sessions
    panels, series, pairs = {}, {}, {}
    for folder in sorted(ROOT.glob('*cache')):
        if (folder / 'benchmark.parquet').exists():
            panels[folder.name], series[folder.name] = cache(folder, sessions)
    require(len(panels) == 7, 'missing panel')
    for a,b in combinations(series, 2):
        x,y = series[a].align(series[b], join='inner')
        pairs[a+' / '+b] = dict(common=len(x), unequal=int((x!=y).sum()),
                                 max_abs_relative_bp=float((x/y-1).abs().max()*1e4))
    return dict(base=BASE, history=history(), panels=panels, spy_pairs=pairs,
                capital=0, orders=[], alpha_found=False, status='research_only')


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2, allow_nan=False))
