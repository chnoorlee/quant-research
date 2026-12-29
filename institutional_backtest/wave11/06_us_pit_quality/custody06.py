"""Offline only. Never send a digest, data or request. See README for trust assumptions."""
import hashlib
import json
import os
import re
import stat
import sys
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def require(ok):
    if not ok:
        raise ValueError('blocked')


def pack(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=True, sort_keys=True,
                      separators=(',', ':')).encode('ascii')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unpack(raw):
    obj = json.loads(raw)
    require(pack(obj) == raw)
    return obj


def exact(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()))


def unhex(s, size=32):
    require(type(s) is str and len(s) == size*2 and re.fullmatch('[a-f0-9]+', s))
    return bytes.fromhex(s)


def utc(s):
    require(type(s) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', s))
    return datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def clock():
    """Call before and after reading one public object in the same process."""
    return [datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), time.monotonic_ns()]


def read_clock(pair):
    require(type(pair) is list and len(pair) == 2 and type(pair[1]) is int and pair[1] >= 0)
    return utc(pair[0]), pair[1]


def elapsed(first, second):
    a, m = read_clock(first)
    b, n = read_clock(second)
    require(a <= b and m < n and abs((b-a).total_seconds() - (n-m)/1e9) <= 2)


def signed(key, domain, payload, signature):
    verifier = Ed25519PublicKey.from_public_bytes(unhex(key))
    verifier.verify(unhex(signature, 64), domain.encode('ascii') + b'\x00' + pack(payload))


def capture(plan, previous, version, published, before, after, data):
    """Prepare a local unsigned public observation, never a trusted timestamp."""
    require(type(data) is bytes and data)
    elapsed(before, after)
    return dict(plan=digest(pack(plan)), previous=previous, version=version,
                published=published, before=before, after=after,
                sha256=digest(data), size=len(data))


def verify(plan, records, read_blob, now):
    exact(plan, 'schema venue feed frozen sessions witness')
    require(plan['schema']=='public-v1' and re.fullmatch('[A-Za-z0-9_.-]{1,80}', plan['feed']))
    tz = ZoneInfo({'XNYS':'America/New_York','XSHG':'Asia/Shanghai'}[plan['venue']])
    sessions = plan['sessions']
    require(type(records) is list and type(sessions) is list and len(records)==len(sessions)>0)
    prior = utc(plan['frozen'])
    previous = None
    versions, days, contents = set(), set(), set()
    for session, record in zip(sessions, records):
        exact(session, 'day open close')
        day = session['day']
        start, end = utc(session['open']), utc(session['close'])
        require(prior < start < end and day not in days and start.weekday() < 5)
        days.add(day)
        exact(record, 'observation witness')
        o, w = record['observation'], record['witness']
        exact(o, 'plan previous version published before after sha256 size')
        exact(w, 'subject seen signature')
        require(o['plan']==digest(pack(plan)) and o['previous']==previous)
        require(re.fullmatch('[A-Za-z0-9_.-]{1,96}',o['version']) and o['version'] not in versions)
        versions.add(o['version'])
        elapsed(o['before'],o['after'])
        a, b = utc(o['before'][0]), utc(o['after'][0])
        pub, seen = utc(o['published']), utc(w['seen'])
        require(start <= pub <= a <= b <= seen <= end and seen-b <= timedelta(seconds=120))
        require(all(t.astimezone(tz).date().isoformat()==day for t in (start,end,pub,a,b,seen)))
        require(seen <= now and w['subject']==digest(pack(o)))
        signed(plan['witness'], 'public-witness-v1',
               dict(subject=w['subject'],seen=w['seen']), w['signature'])
        unhex(o['sha256'])
        require(o['sha256'] not in contents)
        contents.add(o['sha256'])
        data = read_blob(o['sha256'])
        require(type(data) is bytes and type(o['size']) is int and len(data)==o['size']>0
                and digest(data)==o['sha256'])
        prior, previous = end, digest(pack(record))
    require(now-seen <= timedelta(days=1))
    return previous


def review_only(policy, request, now):
    """Check whether human review can begin. No publication facility."""
    exact(policy, 'schema provider project recipient run owner institution')
    require(policy['schema']=='private-v1' and policy['provider'] in ('WRDS','CSMAR'))
    for field in ('project','recipient','run'):
        require(re.fullmatch('[A-Za-z0-9_-]{1,64}', policy[field]))
    exact(request, 'approval owner institution')
    grant = request['approval']
    exact(grant, 'policy issued expires vendor_permission approval_id metric bucket')
    require(grant['policy']==digest(pack(policy)) and grant['vendor_permission'] is True)
    require(re.fullmatch('[A-Za-z0-9_-]{1,64}', grant['approval_id']))
    require(grant['metric']=='coverage' and grant['bucket'] in ('low','medium','high'))
    issued, expires = utc(grant['issued']), utc(grant['expires'])
    require(issued <= now < expires <= issued + timedelta(days=1))
    require(unhex(policy['owner']) != unhex(policy['institution']))
    for role in ('owner','institution'):
        signed(policy[role], 'aggregate-review-v1-'+role, grant, request[role])


def local(path, limit=2**20):
    # Fixed leaf names or validated hex only. Caller controls the private working directory.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),'rb') as stream:
        st = os.fstat(stream.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0 < st.st_size <= limit)
        data = stream.read(limit+1)
        require(len(data)==st.st_size)
        return data


def main(args):
    try:
        mode, pin = args
        unhex(pin)
        raw = local('policy.json')
        require(digest(raw)==pin)
        policy = unpack(raw)
        now = datetime.now(timezone.utc)
        if mode=='public':
            verify(policy, unpack(local('records.json')), lambda h: local(h, 64*2**20), now)
            print('SIGNATURE_AND_FORMAT_ONLY trusted_time=false prospective_days=0 export=false')
        elif mode=='private-review':
            review_only(policy, unpack(local('approval.json')), now)
            print('MANUAL_REVIEW_ONLY export=false')
        else:
            raise ValueError
        return 0
    except Exception:
        print('BLOCKED export=false')
        return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
