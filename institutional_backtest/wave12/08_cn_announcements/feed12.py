"""Reconcile hypothetical externally sealed daily publication inventory.

Only an in-memory protocol. No real import, credential, network or order path.
Caller supplies independently authenticated expectations and receipt anchors.
"""
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from hashlib import sha256
import json
import re


def seal(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Entry:
    notice: str
    revision: int
    predecessor: str
    content: str
    action: str
    published: str
    received: str


@dataclass(frozen=True)
class Page:
    venue: str
    day: str
    index: int
    entries: tuple


@dataclass(frozen=True)
class Expected:
    venue: str
    day: str
    pages: int
    notices: int
    inventory: str
    source_receipt: str


def inventory(pages):
    return seal([asdict(p) for p in pages])


def hex64(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value))


def reconcile(start, end, expected, pages, anchors, stamped):
    """Require every calendar day including holidays. Count only, never release data.

    stamped is an injected local timestamp validator. Anchors are independent
    cumulative seals, keyed by (day, venue). Reconcile a prefix through end.
    """
    start_day, end_day = date.fromisoformat(start), date.fromisoformat(end)
    need(start_day <= end_day, "range")
    dates = [(start_day + timedelta(days=i)).isoformat()
             for i in range((end_day - start_day).days + 1)]
    keys = [(d, venue) for d in dates for venue in ("SSE", "SZSE")]
    need([(x.day, x.venue) for x in expected] == keys, "missing_expected")
    need(set(anchors) == set(keys), "missing_anchor")
    previous = "0"*64
    position = 0
    history = {}
    receipts = set()
    empty = versions = originals = 0
    for exp in expected:
        key = (exp.day, exp.venue)
        need(type(exp.pages) is int and 1 <= exp.pages <= 10000
             and type(exp.notices) is int and exp.notices >= 0, "invalid_total")
        need(hex64(exp.source_receipt) and exp.source_receipt not in receipts,
             "receipt_missing_or_reused")
        receipts.add(exp.source_receipt)
        batch = pages[position:position+exp.pages]
        position += exp.pages
        need(len(batch) == exp.pages, "missing_page")
        need(all((p.day, p.venue) == key and type(p.index) is int and p.index == i
                 for i, p in enumerate(batch, 1)), "page_order")
        entries = [entry for page in batch for entry in page.entries]
        need(len(entries) == exp.notices and exp.inventory == inventory(batch),
             "inventory_mismatch")
        previous = seal([previous, asdict(exp)])
        need(anchors[key] == previous, "anchor_mismatch")
        if not entries:
            empty += 1
        for entry in entries:
            need(entry.notice and entry.notice == entry.notice.strip()
                 and hex64(entry.content), "invalid_entry")
            published = stamped(entry.published)
            received = stamped(entry.received)
            need(published <= received and published.date().isoformat() == exp.day,
                 "chronology")
            need(received.date() == published.date(), "late_receipt_block")
            k = (exp.venue, entry.notice)
            need(type(entry.revision) is int, "version_type")
            if entry.action == "original":
                need(k not in history and entry.revision == 1
                     and entry.predecessor == "", "duplicate_or_backfill")
                originals += 1
            else:
                need(entry.action in ("correction", "withdrawal") and k in history,
                     "orphan_version")
                prev = history[k]
                need(prev.action != "withdrawal" and entry.revision == prev.revision + 1
                     and entry.predecessor == seal(asdict(prev))
                     and published >= stamped(prev.published)
                     and received >= stamped(prev.received), "version_gap")
                versions += 1
            history[k] = entry
    need(position == len(pages), "unbound_page")
    return {"venue_days": len(keys), "sealed_empty": empty, "originals": originals,
            "version_events": versions, "review_required": bool(versions),
            "eligible_for_returns": False}


def lock_calendar(days, start, end, venue_masks, frozen_masks):
    """Check every calendar date against two pre-authenticated daily records.

    Only use as a retrospective consistency check. Never use unexpected future
    closures to select an earlier signal or drop a delayed fill.
    """
    begin, finish = date.fromisoformat(start), date.fromisoformat(end)
    length = (finish-begin).days + 1
    need(length > 0 and set(venue_masks) == set(frozen_masks) == {"SSE", "SZSE"},
         "missing_exchange")
    for venue, mask in venue_masks.items():
        need(len(mask) == length and set(mask) <= {"0","1"}, "mask_gap")
        need(frozen_masks[venue] == seal([venue,start,end,mask]), "mask_replaced")
    common = []
    for i in range(length):
        current = begin + timedelta(days=i)
        if all(m[i] == "1" for m in venue_masks.values()):
            need(current.weekday() < 5, "unexpected_weekend")
            common.append(current.isoformat())
    need(bool(common) and days == common, "session_mismatch")
    return True


@dataclass(frozen=True)
class Disposition:
    issuer_id: str
    notice: str
    public: str
    reviewed: str
    outcome: str


def reserve(rows, inventory_keys, cutoff, stamped):
    """Freeze first completion irrespective of title hit, by permanent issuer.

    inventory_keys must come from an independent full-feed audit covering all
    relevant announcements known at cutoff, including shadow reviews.
    """
    now = stamped(cutoff)
    need(now.strftime("%H:%M:%S") == "15:00:00", "not_signal_close")
    need(len(rows) == len(inventory_keys) == len(set(inventory_keys)), "count")
    need({r.notice for r in rows} == set(inventory_keys), "missing_disposition")
    for row in rows:
        need(row.issuer_id and row.issuer_id == row.issuer_id.strip(), "issuer")
        need(row.outcome in ("eligible", "other_completion", "not_completion"),
             "unresolved")
        need(stamped(row.public) <= stamped(row.reviewed) <= now, "unresolved_at_close")
    first = {}
    for row in sorted(rows, key=lambda r: r.public):
        if row.outcome == "not_completion":
            continue
        prior = first.setdefault(row.issuer_id, row)
        need(prior is row or prior.public != row.public, "simultaneous_first")
    return {issuer: row.notice for issuer, row in first.items()
            if row.outcome == "eligible"}


def prepare_pair(engine, doc, reviews, activation, version_through, issuer_id,
                 rows, inventory_keys, calendar, start, end, masks, frozen,
                 members, reconciled, lookback):
    """Single-event synthetic wiring test. Does not authorize production.

    The calendar lock audits a realized path after the fact. No future dates
    enter peer selection. One close snapshot, one event. Batch users must
    call match with all qualified issuers at that close together.
    """
    need(reconciled.get("review_required") is False and
         reconciled.get("originals",0) >= len(rows) and
         reconciled.get("venue_days",0) >= 2, "unresolved_feed")
    lock_calendar(calendar, start, end, masks, frozen)
    selected = reserve(rows, inventory_keys, version_through, engine.checked_stamp)
    need(selected == {issuer_id: doc.notice}, "not_unique_first")
    row = next(x for x in rows if x.notice == doc.notice)
    need(row.public == doc.published and row.reviewed == max(r.reviewed for r in reviews),
         "cross_record_clock")
    dates = engine.timing(doc, reviews, calendar, activation, version_through, True)
    index = calendar.index(dates[0])
    need(index >= 19 and calendar[index-19:index+1] == lookback, "control_lookback")
    pairs = engine.match([doc.issuer], members, version_through)
    return dict(pair_count=len(pairs), timing_checks=len(dates),
                real_import="BLOCKED", eligible_for_returns=False)
