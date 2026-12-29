"""Offline, prospective design only. No document import or trading interface."""
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
import re
import sys

SH = timezone(timedelta(hours=8))
EXCLUDED = ("更正", "修订", "补充", "更新", "撤销", "注销完成", "完成注销")
POSITIVE = ("实施结果", "实施完毕", "完成")


def trigger(title):
    title = "".join(title.split())
    return ("回购" in title and any(t in title for t in POSITIVE)
            and not any(t in title for t in EXCLUDED))


def legacy_route(title):
    # Deliberately naive negative control, never a selection rule.
    return "review" if trigger(title) else "ignore"


def route(title):
    if trigger(title):
        return "review"
    return "shadow" if "回购" in "".join(title.split()) else "other"


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked_stamp(s):
    require(isinstance(s, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+08:00", s), "exact_local_clock")
    t = datetime.fromisoformat(s)
    require(t.time() != time.min, "midnight_placeholder")
    return t


def check_hash(s):
    require(isinstance(s, str) and re.fullmatch("[0-9a-f]{64}", s), "bad_digest")


@dataclass(frozen=True)
class Document:
    issuer: str
    plan: str
    notice: str
    title: str
    published: str
    observed: str
    content: str
    publication_receipt: str
    observation_receipt: str


@dataclass(frozen=True)
class Review:
    reviewer: str
    document: str
    reviewed: str
    # plan digest, purpose at both endpoints, method, completion state,
    # quantity, no intervening change, not restricted shares
    facts: tuple


def binding(doc):
    return digest(asdict(doc))


def timing(doc, reviews, calendar, activation, version_through, first_seen):
    """Caller would need independently authenticated clock, calendar and archive."""
    for h in (doc.content, doc.publication_receipt, doc.observation_receipt):
        check_hash(h)
    require(doc.publication_receipt != doc.observation_receipt, "receipt_reuse")
    require(all(isinstance(x, str) and x.strip() for x in
                (doc.issuer, doc.plan, doc.notice)), "missing_id")
    require(trigger(doc.title), "outside_frozen_title")
    require(first_seen is True, "prior_completion")
    start = checked_stamp(activation)
    release, observed = map(checked_stamp, (doc.published, doc.observed))
    require(start < release <= observed, "clock_or_backfill")
    require(len(reviews) == 2 and all(re.fullmatch(r"[A-Z0-9_-]{1,32}", r.reviewer) for r in reviews)
            and len({r.reviewer for r in reviews}) == 2,
            "two_reviewers")
    latest = observed
    for r in reviews:
        require(r.reviewer.strip() and r.document == binding(doc), "review_binding")
        stamp = checked_stamp(r.reviewed)
        require(stamp >= observed, "premature_review")
        latest = max(latest, stamp)
    facts = reviews[0].facts
    require(digest(facts) == digest(reviews[1].facts), "disagreement")
    plan_hash, original, final, method, state, qty, stable, unrestricted = facts
    check_hash(plan_hash)
    require(original == final == "reduce_capital_only" and method == "open_market"
            and state == "completed" and type(qty) is int and qty > 0
            and stable is True and unrestricted is True, "facts")
    days = [date.fromisoformat(x) for x in calendar]
    require(days == sorted(set(days)) and all(d.weekday() < 5 for d in days),
            "calendar_invalid")
    require(days and days[0] <= latest.date(), "calendar_prefix")
    later = [d for d in days if d > latest.date()]
    require(len(later) >= 7, "calendar_short")
    close = datetime.combine(later[0], time(15), SH)
    require(checked_stamp(version_through) == close, "close_version_missing")
    return [d.isoformat() for d in (later[0], later[1], later[6])]


@dataclass(frozen=True)
class Member:
    code: str
    venue: str
    industry: str
    float_fen: int
    completion_20: bool
    asof: str


def match(events, members, close):
    """All inputs locked at the common signal close. No future fill information."""
    require(checked_stamp(close).time() == time(15), "not_close")
    pool = {x.code: x for x in members}
    require(len(pool) == len(members) and len(set(events)) == len(events), "duplicate")
    require(all(m.asof == close and type(m.float_fen) is int and m.float_fen > 0
                and m.venue in ("SSE", "SZSE") and m.industry.strip()
                and re.fullmatch(r"6[0-9]{5}" if m.venue == "SSE" else r"0[0-9]{5}", m.code)
                and type(m.completion_20) is bool for m in members), "incomplete_PIT")
    used, pairs = set(events), []
    for code in sorted(events):
        require(code in pool and pool[code].completion_20, "event_not_bound")
        x = pool[code]
        eligible = [p for p in members if p.code not in used and not p.completion_20
                    and (p.industry, p.venue) == (x.industry, x.venue)
                    and 5*p.float_fen >= 4*x.float_fen and 4*p.float_fen <= 5*x.float_fen]
        require(eligible, "unmatched_block_batch")
        control = min(eligible, key=lambda p: (abs(p.float_fen-x.float_fen), p.code))
        pairs.append((code, control.code))
        used.add(control.code)
    return pairs


def report():
    cases = ["回购实施结果", "回购方案实施完毕", "完成回购", "回购结果暨股份变动公告",
             "回购结果更正", "回购股份注销完成", "回购进展", "年度报告"]
    return dict(scope="synthetic titles only", legacy=[legacy_route(t) for t in cases],
                repaired=[route(t) for t in cases], frozen_hits=sum(map(trigger, cases)),
                real_import="BLOCKED", performance=None, prospective_days=0)


if __name__ == "__main__":
    if sys.argv[1:] != ["--synthetic"]:
        raise SystemExit(2)
    print(json.dumps(report(), indent=2))
