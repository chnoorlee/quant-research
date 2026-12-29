"""Structural checks only. Calendar and terminal digest require independent custody."""
from datetime import date
from hashlib import sha256
import json
import re


def chain(previous, row):
    data = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256((previous + data).encode()).hexdigest()


def check(bundle, market, count, custody=None):
    try:
        # The caller must source these pins separately from the submitted log.
        if not custody or any(bundle[k] != custody[k] for k in
                              ("freeze", "anchor", "frozen_after", "as_of", "market")):
            return False
        freeze, anchor = custody["freeze"], custody["anchor"]
        if sha256(json.dumps(bundle["sessions"]).encode()).hexdigest() != custody["calendar_sha256"]:
            return False
        dates, rows = bundle["sessions"], bundle["records"]
        start = date.fromisoformat(bundle["frozen_after"])
        end = date.fromisoformat(bundle["as_of"])
        prior = start
        if (bundle["market"] != market or not re.fullmatch("[0-9a-f]{64}", freeze)
                or len(dates) != len(rows) or len(rows) != count or count < 252):
            return False
        head = freeze
        for session, row in zip(dates, rows, strict=True):
            t = date.fromisoformat(session)
            if (not prior < t <= end or t.weekday() >= 5 or row["session"] != session
                    or row["freeze"] != freeze or row["market"] != market):
                return False
            for field in ("targets", "orders", "fills", "costs"):
                if not re.fullmatch("[0-9a-f]{64}", row[field]):
                    return False
            head = chain(head, row)
            prior = t
        return head == anchor
    except (KeyError, TypeError, ValueError):
        return False
