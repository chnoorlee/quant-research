"""Offline contract check for independently verified input only."""

from datetime import datetime
from zoneinfo import ZoneInfo


def window(released, sessions, *, verified):
    """Caller certifies original version, actual timestamp and complete official sessions."""
    if (
        verified is not True
        or not isinstance(released, datetime)
        or released.utcoffset() is None
    ):
        raise ValueError("unverified PIT")
    local = released.astimezone(ZoneInfo("Asia/Shanghai"))
    if local.time() == datetime.min.time() or sorted(set(sessions)) != sessions:
        raise ValueError("placeholder time or invalid calendar")
    days = [d for d in sessions if d > local.date()]
    if len(days) < 7:
        raise ValueError("incomplete window")
    return days[:7]


def lot_return(days, records, bps=10):
    """Input is one official session record per day, with externally audited status."""
    if len(days) != 7 or sorted(set(days)) != days or bps not in (0, 5, 10, 25, 50):
        raise ValueError("invalid horizon/cost")
    for d in days:
        r = records[d]
        if r["listed_action_free_verified"] is not True or type(r["halt"]) is not bool:
            raise ValueError("missing status, action or delisting")
        if not r["halt"] and not (
            0 < r["lower"] <= r["open"] <= r["upper"] < float("inf")
        ):
            raise ValueError("unverified open or limits")

    def blocked(r):
        return r["halt"] or not r["lower"] < r["open"] < r["upper"]

    buy, sell = records[days[1]], records[days[6]]
    if blocked(buy):
        return None
    if blocked(sell):
        raise ValueError("unresolved exit")

    def amount(r, sign):
        gross = 100 * r["open"]
        fees = max(5, gross * min(bps, 5) / 10000)
        fees += gross * (max(0, bps - 5) + 0.1 + (5 if sign < 0 else 0)) / 10000
        return gross + sign * fees

    return amount(sell, -1) / amount(buy, 1) - 1
