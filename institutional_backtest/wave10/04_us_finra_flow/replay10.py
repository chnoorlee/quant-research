"""Offline evaluation of pinned metadata or verification of new local captures."""
import argparse
import json
from datetime import datetime
from cnms10 import DATES, OLD, PRIVATE, ROOT, digest, stamp, verify


def inspect(meta, body):
    if digest(body) != meta['sha256'] or len(body) != meta['size']:
        raise ValueError('snapshot integrity')
    if meta['http'] != '200' or meta['curl']:
        return dict(meta, verified=False)
    try:
        verify(body,meta['day'])
    except ValueError:
        return dict(meta, verified=False)
    return dict(meta, verified=True)


def select(triple, rows):
    day, decision, entry = triple
    end = stamp(decision)
    if not stamp(day) < end < stamp(entry,9,30):
        raise ValueError('invalid session order')
    by_time = {}
    for r in rows:
        if r['day'] != day:
            continue
        start, received = map(datetime.fromisoformat,(r['start'],r['received']))
        if not start.tzinfo or not received.tzinfo or received < start:
            raise ValueError('clock')
        if not stamp(day) < start <= received <= end:
            continue
        if r['http'] != '200' or r['curl']:
            continue
        if received in by_time and by_time[received]['sha256'] != r['sha256']:
            raise ValueError('ambiguous vintage')
        by_time[received] = r
    if not by_time:
        return 'no_receipt'
    latest = by_time[max(by_time)]
    return latest['sha256'] if latest['verified'] else 'invalid_latest'


def report(rows):
    old = json.loads((OLD/'audit.json').read_text())
    assert len(old)==84 and len({r['signal'] for r in old})==84
    old_n = sum(datetime.fromisoformat(r['retrieved']) <= stamp(r['entry'].replace('-',''))
                for r in old)
    out = dict(previous=dict(total=len(old),mtime_pass=sum(r['reason']=='ok' for r in old),
                             received_by_next_close=old_n), days=[], anchored_months=0,
               performance=None, status='data_blocked')
    for i,triple in enumerate(DATES):
        day, decision, entry = triple
        obs = [r for r in rows if r['day']==day]
        out['days'].append(dict(day=day,role='monthly' if i<4 else 'control',
            decision=stamp(decision).isoformat(), earliest_open=stamp(entry,9,30).isoformat(),
            attempts=len(obs), verified=sum(r['verified'] for r in obs),
            distinct_versions=len({r['sha256'] for r in obs if r['verified']}),
            local_only=select(triple,rows),
            receipt_minutes_after_close=[round((datetime.fromisoformat(r['received'])-
                                             stamp(day)).total_seconds()/60,2) for r in obs]))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--local',action='store_true')
    args = parser.parse_args()
    if args.local:
        rows = [inspect(json.loads(p.read_text()),p.with_suffix('.bin').read_bytes())
                for p in sorted(PRIVATE.glob('*.json'))]
        if not rows:
            raise SystemExit('no private snapshots')
        print(json.dumps(dict(receipts=rows,audit=report(rows)),indent=2))
    else:
        evidence = json.loads((ROOT/'evidence.json').read_text())
        if report(evidence['receipts']) != evidence['audit']:
            raise SystemExit('metadata replay mismatch')
        print('metadata replay matched; no independent timestamp anchors')


if __name__ == '__main__':
    main()
