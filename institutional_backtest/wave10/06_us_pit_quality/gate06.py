"""Offline only. All external evidence, session clocks and anchors need independent custody."""
import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def get(store, key):
    check(isinstance(key, str) and re.fullmatch('[0-9a-f]{64}', key), 'invalid key')
    file = store / key
    check(not file.is_symlink(), 'link')
    data = file.read_bytes()
    check(sha(data) == key and data, 'corrupt or empty object')
    return data


def put(store, data):
    check(type(data) is bytes and data, 'empty snapshot')
    key = sha(data)
    try:
        with (store / key).open('xb') as out:
            out.write(data)
    except FileExistsError:
        pass
    get(store, key)
    return key


def stamp(s):
    check(type(s) is str and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', s), 'UTC seconds')
    return datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def admit(store, key, expected_ids, close, delay_seconds):
    """Check one externally pinned full daily US security master extract."""
    raw = get(store, key)
    obj = json.loads(raw)
    check(encode(obj) == raw and obj['close'] == close, 'canonical day')
    t = stamp(close)
    check(type(delay_seconds) is int and delay_seconds >= 0, 'delay')
    check(expected_ids and len(set(expected_ids)) == len(expected_ids) and
          all(type(i) is str and i.strip() for i in expected_ids), 'master')
    check(set(obj['rows']) == set(expected_ids), 'coverage')
    active = []
    for i, r in obj['rows'].items():
        for field in ('vendor', 'second_vendor', 'price_version', 'action_version', 'license_id'):
            check(type(r[field]) is str and r[field].strip(), field)
        check(r['vendor'].strip().casefold() != r['second_vendor'].strip().casefold(), 'same vendor')
        refs = ('raw_price', 'actions', 'membership', 'delisting', 'independent_replay')
        check(len({r[f] for f in refs}) == len(refs), 'duplicate evidence')
        for field in refs:
            get(store, r[field])
        # Bundle availability uses latest constituent publication and receipt.
        check(stamp(r['effective']) <= t and stamp(r['published']) <= stamp(r['received'])
              and stamp(r['received']) + timedelta(seconds=delay_seconds) <= t, 'late')
        check(r['published'][:10] == r['session'] == close[:10] and r['reconciled'] is True, 'day/replay')
        state = r['state']
        check(state in ('active', 'outside', 'delisted'), 'state')
        if state == 'delisted':
            check(stamp(r['exit']) <= t and number(r['exit_return']) and
                  r['exit_return'] >= -1, 'exit evidence')
        else:
            check(r['exit'] is None and r['exit_return'] is None, 'future exit')
        if state == 'active':
            check(all(number(r[f]) and r[f] > 0 for f in
                      ('volume', 'unadjusted', 'adjusted', 'factor')), 'price')
            check(math.isclose(r['unadjusted'] * r['factor'], r['adjusted'],
                               rel_tol=1e-9), 'adjustment')
            active.append(i)
    check(active, 'empty universe')
    return sorted(active)


def split(sessions, ends, v, c, embargo):
    """Indices v,c start validation and confirmation. Ends are inclusive label timestamps."""
    dates = list(map(stamp, sessions))
    check(dates == sorted(set(dates)) and len(dates) == len(ends), 'sessions')
    check(all(type(i) is int for i in (v,c,embargo)) and 0 < v < c < len(dates)
          and embargo >= 1, 'boundaries')
    result = {}
    for name, start, stop in [('development',0,v), ('validation',v,c), ('confirmation',c,len(dates))]:
        kept = []
        limit = stop - embargo if stop != len(dates) else stop
        for i in range(start,stop):
            end = stamp(ends[i])
            check(end >= dates[i], 'backward label')
            if limit > start and end <= dates[limit-1]:
                kept.append(i)
        check(kept, 'empty split')
        result[name] = kept
    return result


def plan(store, ids, schedule, freeze, parameters, delay):
    """Schedule is a verified exchange calendar supplied by reviewer, pairs of close/next open."""
    check(schedule and ids and len(set(ids)) == len(ids) and all(
        type(i) is str and i.strip() for i in ids), 'universe')
    check(type(delay) is int and delay >= 0, 'delay')
    last = stamp(freeze)
    for close, opening in schedule:
        check(last < stamp(close) < stamp(opening), 'schedule')
        last = stamp(opening)
    get(store, parameters)
    return put(store, encode(dict(ids=ids, schedule=schedule, freeze=freeze, parameters=parameters,
                                  delay=delay, commission_bp=5, slippage_bp=5, capital=0)))


def append(store, policy, previous, snapshot, close, sealed, targets):
    if previous is not None:
        prior = json.loads(get(store, previous))
        replay(store, policy, previous, prior['index'] + 1)
    return _record(store, policy, previous, snapshot, close, sealed, targets)


def _record(store, policy, previous, snapshot, close, sealed, targets):
    p = json.loads(get(store, policy))
    check(plan(store, p['ids'], p['schedule'], p['freeze'], p['parameters'], p['delay'])
          == policy, 'noncanonical policy or cost change')
    index = 0
    if previous is not None:
        prior = json.loads(get(store, previous))
        check(prior['policy'] == policy, 'plan changed')
        index = prior['index'] + 1
    check(index < len(p['schedule']), 'end')
    day, opening = p['schedule'][index]
    check(day == close and stamp(close) <= stamp(sealed) < stamp(opening), 'late or skipped')
    eligible = admit(store, snapshot, p['ids'], close, p['delay'])
    check(set(targets) == set(eligible) and all(number(x) and x >= 0 for x in targets.values())
          and sum(targets.values()) <= 1, 'explicit long-only weights')
    return put(store, encode(dict(policy=policy, previous=previous, index=index, snapshot=snapshot,
        close=close, sealed=sealed, earliest_open=opening, targets=targets, orders=[], fills=[],
        realized_cost=None, mode='offline_shadow', verified_prospective_days=0)))


def replay(store, policy, head, count):
    check(type(count) is int and count > 0, 'count')
    for index in reversed(range(count)):
        row = json.loads(get(store, head))
        check(row['index'] == index and row['policy'] == policy, 'anchor')
        check(_record(store, policy, row['previous'], row['snapshot'], row['close'],
                     row['sealed'], row['targets']) == head, 'mutation')
        head = row['previous']
    check(head is None, 'genesis')
    return dict(records=count, verified_prospective_days=0, capital=0)
