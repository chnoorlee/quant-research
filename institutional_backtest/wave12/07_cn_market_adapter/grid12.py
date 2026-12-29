"""Check joined evidence keys, never infer eligibility or submit orders.

Input keys are (permanent security ID, exchange session) pairs.
Use in a permitted environment only. Never feed vendor data to AI.
"""
from datetime import date


def expected_grid(calendar, lifetimes, start_date="2025-01-01", end_date="2025-12-31"):
    """Return security days plus separate delisting events (removal excluded).
    Include halted days and non-trading gaps before removal in the required
    state grid. Do not require a fabricated price on a blocked day.
    """
    if not calendar or tuple(sorted(set(calendar))) != tuple(calendar):
        raise ValueError("calendar")
    sessions = [date.fromisoformat(d) for d in calendar]
    left, right = date.fromisoformat(start_date), date.fromisoformat(end_date)
    if not left <= sessions[0] <= sessions[-1] <= right:
        raise ValueError("calendar outside study")
    keys, exits, seen = set(), set(), set()
    for identity, listed, removed in lifetimes:
        if not identity or identity in seen:
            raise ValueError("permanent ID required")
        seen.add(identity)
        start = date.fromisoformat(listed)
        end = date.fromisoformat(removed) if removed else date.max
        if end <= start:
            raise ValueError("lifetime")
        keys.update((identity,t.isoformat()) for t in sessions if start <= t < end)
        if left <= end <= right:
            exits.add((identity,end.isoformat()))
    if not keys:
        raise ValueError("empty grid")
    return keys, exits


def reconcile(expected, observed):
    """Counts alone cannot detect duplicate substitution or a shifted join."""
    if expected is None:
        return {"denominator":None,"coverage":None,"exact":False}
    target = set(expected)
    if len(target) != len(expected):
        raise ValueError("non-unique reference")
    found = set()
    duplicates = 0
    for key in observed:
        if key in found:
            duplicates += 1
        found.add(key)
    return dict(denominator=len(target), matched=len(target & found),
                missing=len(target-found), extra=len(found-target),
                duplicates=duplicates,
                coverage=len(found & target)/len(target) if target else None,
                exact=bool(target) and target == found and not duplicates)
