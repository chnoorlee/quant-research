"""Recheck repository inputs without modifying them."""
import argparse
import io
import json
from gate06 import ROOT, check, sha
from pathlib import Path

PINS = json.loads(Path(__file__).with_name("evidence.json").read_bytes())["inputs"]

PANELS = ('data_cache','etf_data_cache','sector_data_cache','volatility_market_cache',
          'tailrisk_market_cache','positioning_market_cache','macro_market_cache')
FIELDS = ('open','high','low','close','volume','benchmark')


def audit(root=ROOT):
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    out = dict(status='research_only', verified_prospective_days=0, capital=0,
               admitted_panels=0, panels={}, inputs={}, errors={})

    def read(name, spec=None):
        raw = (root / name).read_bytes()
        out['inputs'][name] = sha(raw)
        check(PINS[name] == sha(raw), 'input drift ' + name)
        if spec is not None:
            check(len(raw) == spec['bytes'] and sha(raw) == spec['sha256'], name)
        return raw

    for panel in PANELS:
        result = out['panels'][panel] = dict(verified=0, blockers=[
            'normalized_only','no_PIT_master','no_exit_returns','no_action_vintages',
            'no_receipt_history','no_independent_replay','license_not_verified'])
        try:
            m = json.loads(read(panel+'/manifest.json'))
            result.update(bars=m['bars'], requested=len(m['requested_symbols']),
                          retained=len(m['included_symbols']), downloaded=m['downloaded_at_utc'])
            for field in FIELDS:
                name = field+'.parquet'
                raw = read(panel+'/'+name, m['cache_files'][name])
                table = pq.read_table(io.BytesIO(raw))
                check(table.num_rows == m['bars'], 'bars')
                if field == 'volume':
                    result['nonpositive'] = sum(pc.sum(pc.less_equal(table[i],0)).as_py()
                                                for i in m['included_symbols'])
                    if result['nonpositive']:
                        result['blockers'].append('nonpositive_volume')
                result['verified'] += 1
        except Exception as e:
            out['errors'][panel] = type(e).__name__ + ': ' + str(e).replace(str(root),'ROOT')
    try:
        path = 'results/paper_trade/'
        manifest = json.loads(read(path+'artifact_manifest.json'))
        read(path+'next_session_targets.csv', manifest['next_session_targets.csv'])
        paper = json.loads(read(path+'paper_snapshot.json', manifest['paper_snapshot.json']))
        out['legacy_paper'] = {k:paper[k] for k in ('status','created_at_utc','exchange_calendar_validated')}
        out['legacy_paper']['blockers'] = ['historical_snapshot','no_external_daily_chain']
        check(sha(read('alpha_acceptance_contract.yaml')) ==
              '8471d10228fe84fb38d566af232ff58f09bb59a2931f8829bf0c2ce950443a75','contract')
        ledger = json.loads(read('next_wave/integration/ledger.json'))
        check(ledger['global_registered_trials']==49 and ledger['alpha_found'] is False,'registry')
    except Exception as e:
        out['errors']['controls'] = type(e).__name__ + ': ' + str(e).replace(str(root),'ROOT')
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--require-admission', action='store_true')
    args = parser.parse_args()
    data = audit()
    print(json.dumps(data, indent=2, sort_keys=True))
    raise SystemExit(1 if data['errors'] else 2 if args.require_admission else 0)
