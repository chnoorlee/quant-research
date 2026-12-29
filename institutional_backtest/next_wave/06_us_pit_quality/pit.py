"""As-of joins for one field and a point-in-time membership event stream."""
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite


def digest(data):
    return sha256(data).hexdigest()


def verified(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"snapshot mismatch {path}")
    return data


def freeze(path, data):
    """Caller retains returned digest separately in a trusted ledger."""
    with path.open("xb") as out:
        out.write(data)
    return digest(data)


def utc(t):
    if not isinstance(t, datetime) or t.utcoffset() is None or t != t:
        raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)


@dataclass(frozen=True)
class Event:
    asset: str  # permanent security id
    effective: datetime
    published: datetime
    received: datetime
    value: float


def asof(events, close, lag=timedelta(0)):
    """Latest effective eligible observation, latest publication for that observation."""
    close = utc(close)
    if not isinstance(lag, timedelta) or lag != lag or lag < timedelta(0):
        raise ValueError("invalid lag")
    seen, best = set(), {}
    for e in events:
        key = e.asset
        eff, pub, rec = map(utc, (e.effective, e.published, e.received))
        if not isinstance(key, str) or not key.strip() or rec < pub or not isfinite(e.value):
            raise ValueError("invalid event")
        if (key, eff, pub) in seen:
            raise ValueError("ambiguous vintage")
        seen.add((key, eff, pub))
        if max(eff, pub + lag, rec) <= close:
            if key not in best or (eff, pub) > best[key][:2]:
                best[key] = (eff, pub, e)
    return {k: v[2] for k, v in best.items()}


def inclusion(ids, membership, facts, close, lag, max_age):
    """Return a reason for every requested security, never drop unknowns silently."""
    ids = list(ids)
    membership = list(membership)
    if len(ids) != len(set(ids)) or any(not isinstance(i, str) or not i.strip() for i in ids):
        raise ValueError("invalid ids")
    if any(e.value not in (0, 1) for e in membership) or not max_age >= timedelta(0):
        raise ValueError("invalid membership or age")
    members = asof(membership, close, lag)
    values = asof(facts, close, lag)
    result = {}
    for i in ids:
        if i not in members:
            reason = "unknown_membership"
        elif not members[i].value:
            reason = "excluded"
        elif i not in values:
            reason = "missing"
        elif utc(close) - utc(values[i].effective) > max_age:
            reason = "stale"
        else:
            reason = "included"
        result[i] = reason
    return result


def next_open(calendar, close, available_opens):
    """Fail on an omitted next session, including halts, never skip to a later row."""
    import pandas as pd
    t = pd.Timestamp(utc(close))
    day = t.tz_convert(calendar.tz).normalize().tz_localize(None)
    if calendar.session_close(day) != t:
        raise ValueError("not a scheduled close")
    target = calendar.session_open(calendar.next_session(day))
    if sum(utc(x) == target for x in available_opens) != 1:
        raise ValueError("next open missing or ambiguous")
    return target
