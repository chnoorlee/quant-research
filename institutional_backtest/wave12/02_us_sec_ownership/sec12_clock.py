"""Illustrative reject-only metadata checks; no external feed, CLI or price path."""
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')


def check_sequence(events, sessions):
    """Verify supplied chronological pairs, not exchange authenticity.

    sessions: complete ordered tuples of timezone-aware (open, close).
    events: (accession, filed_date_et, public, received, signal, entry, exit).
    Caller must separately authenticate publication source and venue calendar.
    """
    if not sessions or not events:
        raise ValueError('empty evidence')
    prior_close = None
    for start,end in sessions:
        if not aware(start) or not aware(end) or not start < end:
            raise ValueError('invalid session')
        if eastern(start)!=eastern(end) or eastern(start).weekday()>=5:
            raise ValueError('invalid trading date')
        if prior_close and (prior_close>=start or eastern(prior_close)>=eastern(start)):
            raise ValueError('duplicate or unordered session')
        prior_close = end
    seen = set()
    for key,day,published,received,signal,entry,exit_time in events:
        if not key or key in seen:
            raise ValueError('missing or reused accession')
        seen.add(key)
        if not all(aware(dt) for dt in (published,received,signal,entry,exit_time)):
            raise ValueError('missing time or timezone')
        if eastern(published)!=day:
            raise ValueError('publication date requires reconciliation')
        if not published<=received<=signal:
            raise ValueError('unavailable by close')
        if eastern(sessions[0][0])>day:
            raise ValueError('missing calendar prefix')
        idx = next((i for i,(_,close) in enumerate(sessions) if eastern(close)>day),None)
        if idx is None or idx+21>=len(sessions):
            raise ValueError('insufficient horizon')
        if (signal,entry,exit_time)!=(sessions[idx][1],sessions[idx+1][0],sessions[idx+21][0]):
            raise ValueError('wrong horizon or same-session fill')
    return len(seen)


def aware(dt):
    return isinstance(dt,datetime) and dt.utcoffset() is not None


def eastern(dt):
    return dt.astimezone(ET).date()
