"""Synthetic negative controls. No private data or network."""
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("cn12_isolated", ROOT / "cn12.py")
c = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = c
spec.loader.exec_module(c)

CAL = ["2030-01-" + str(i).zfill(2) for i in [2, 3, 4, 7, 8, 9, 10, 11, 14, 15]]
CLOSE = "2030-01-04T15:00:00+08:00"
DOC = c.Document("600001", "p", "n", "回购实施结果", "2030-01-02T15:20:00+08:00",
                 "2030-01-02T16:20:00+08:00", "a"*64, "b"*64, "c"*64)
FACTS = ("d"*64, "reduce_capital_only", "reduce_capital_only", "open_market",
         "completed", 500, True, True)
A = c.Review("A", c.binding(DOC), "2030-01-02T17:00:00+08:00", FACTS)
B = c.Review("B", c.binding(DOC), "2030-01-03T08:00:00+08:00", FACTS)
EVENT = c.Member("600001", "SSE", "I", 100, True, CLOSE)
PEER = replace(EVENT, code="600002", completion_20=False)


def run_time(**kw):
    args = dict(doc=DOC, reviews=[A, B], calendar=CAL,
                activation="2030-01-02T08:00:00+08:00", version_through=CLOSE, first_seen=True)
    return c.timing(**dict(args, **kw))


class Timing(unittest.TestCase):
    def test_late_review(self):
        self.assertEqual(run_time(), [CAL[2], CAL[3], CAL[8]])

    def test_title_shadow(self):
        self.assertFalse(c.trigger("回购结果暨股份变动公告"))
        self.assertEqual(c.route("回购结果暨股份变动公告"), "shadow")
        self.assertEqual(c.route("回购实施结果（修订）"), "shadow")
        self.assertEqual(c.route("回购股份注销完成"), "shadow")

    def test_clocks(self):
        for stamp in ["2030-01-02", "2030-01-02T00:00:00+08:00",
                      "2030-01-02T17:00:00+08:00", "2030-01-02T15:20:00Z"]:
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                run_time(doc=replace(DOC, published=stamp))

    def test_review(self):
        for r in [A, replace(B, facts=FACTS[:-1]+(1,)), replace(B, document="a"*64),
                  replace(B, reviewed=DOC.published)]:
            with self.subTest(r=r), self.assertRaises(ValueError):
                run_time(reviews=[A, r])

    def test_facts(self):
        for i, value in [(1, "mixed"), (2, "employees"), (3, "restricted"),
                         (4, "terminated"), (5, True), (5, 0), (6, False), (7, False)]:
            facts = FACTS[:i] + (value,) + FACTS[i+1:]
            with self.subTest(i=i), self.assertRaises(ValueError):
                run_time(reviews=[replace(r, facts=facts) for r in [A, B]])

    def test_empty_or_bad_calendar(self):
        for days in ([], CAL[:5], CAL[::-1], CAL + [CAL[-1]]):
            with self.assertRaises(ValueError):
                run_time(calendar=days)

    def test_exclusions(self):
        with self.assertRaises(ValueError):
            run_time(first_seen=False)
        with self.assertRaises(ValueError):
            run_time(version_through=DOC.observed)

    def test_duplicate_reviewer_whitespace(self):
        with self.assertRaises(ValueError):
            run_time(reviews=[A, replace(B, reviewer="A ")])


class Matching(unittest.TestCase):
    def test_deterministic(self):
        e2 = replace(EVENT, code="600004")
        p2 = replace(PEER, code="600003")
        self.assertEqual(c.match([e2.code, EVENT.code], [p2, e2, PEER, EVENT], CLOSE),
                         [(EVENT.code, PEER.code), (e2.code, p2.code)])

    def test_boundaries(self):
        for size in [80, 125]:
            self.assertTrue(c.match([EVENT.code], [EVENT, replace(PEER, float_fen=size)], CLOSE))
        for peer in [replace(PEER, float_fen=79), replace(PEER, float_fen=126),
                     replace(PEER, asof=DOC.published), replace(PEER, completion_20=True),
                     replace(PEER, industry="J"), replace(PEER, venue="SZSE")]:
            with self.assertRaises(ValueError):
                c.match([EVENT.code], [EVENT, peer], CLOSE)

    def test_no_reuse(self):
        e2 = replace(EVENT, code="600004")
        with self.assertRaises(ValueError):
            c.match([EVENT.code, e2.code], [EVENT, e2, PEER], CLOSE)

    def test_issuer_exchange_conflict(self):
        impossible = replace(PEER, code="000001")
        with self.assertRaises(ValueError):
            c.match([EVENT.code], [EVENT, impossible], CLOSE)

    def test_replay(self):
        self.assertEqual(c.report(), json.loads((ROOT / "results.json").read_text()))

feed_spec = importlib.util.spec_from_file_location("feed12_isolated", ROOT / "feed12.py")
f = importlib.util.module_from_spec(feed_spec)
sys.modules[feed_spec.name] = f
feed_spec.loader.exec_module(f)


class Feed(unittest.TestCase):
    def setUp(self):
        self.first, self.last = "2030-01-05", "2030-01-06"
        self.original = f.Entry("N", 1, "", "a"*64, "original",
                                self.first+"T16:00:00+08:00", self.first+"T16:01:00+08:00")
        self.change = f.Entry("N", 2, f.seal(f.asdict(self.original)), "b"*64, "correction",
                              self.last+"T08:00:00+08:00", self.last+"T08:01:00+08:00")
        self.pages = [f.Page("SSE", self.first, 1, (self.original,)),
                      f.Page("SZSE", self.first, 1, ()),
                      f.Page("SSE", self.last, 1, (self.change,)),
                      f.Page("SZSE", self.last, 1, ())]

    def seals(self):
        # Synthetic seals test consistency only. Cannot prove source identity.
        expected, anchors, prev = [], {}, "0"*64
        for i,p in enumerate(self.pages):
            e = f.Expected(p.venue, p.day, 1, len(p.entries), f.inventory([p]), f.seal(i))
            expected.append(e)
            prev = f.seal([prev, f.asdict(e)])
            anchors[(p.day,p.venue)] = prev
        return expected, anchors

    def check(self, expected=None, anchors=None, pages=None):
        a,b = self.seals()
        return f.reconcile(self.first, self.last, a if expected is None else expected,
                           self.pages if pages is None else pages,
                           b if anchors is None else anchors, c.checked_stamp)

    def test_weekend_version(self):
        self.assertEqual(self.check(), dict(venue_days=4, sealed_empty=2, originals=1,
                                           version_events=1, review_required=True,
                                           eligible_for_returns=False))

    def test_missing(self):
        e,a = self.seals()
        for patch in [dict(expected=e[:-1]), dict(anchors={}), dict(pages=self.pages[:-1]),
                      dict(pages=self.pages[::-1]), dict(pages=self.pages+[self.pages[0]])]:
            with self.subTest(patch=list(patch)), self.assertRaises(ValueError):
                self.check(**patch)

    def test_changed_inventory(self):
        e,a = self.seals()
        self.pages[2] = replace(self.pages[2], entries=())
        with self.assertRaisesRegex(ValueError, "inventory_mismatch"):
            self.check(expected=e, anchors=a)
        with self.assertRaisesRegex(ValueError, "anchor_mismatch"):
            self.check(anchors=a)

    def test_bad_versions(self):
        for entry in [replace(self.change, predecessor="0"*64),
                      replace(self.change, revision=3),
                      replace(self.change, notice="missing"),
                      replace(self.change, action="original"),
                      replace(self.change, received="2030-01-07T01:00:00+08:00")]:
            self.pages[2] = replace(self.pages[2], entries=(entry,))
            with self.assertRaises(ValueError):
                self.check()


class PointInTime(unittest.TestCase):
    def test_missing_middle(self):
        # Sorted unique weekdays alone cannot identify this deletion.
        self.assertNotEqual(run_time(calendar=CAL[:3]+CAL[4:]), run_time())
        masks = dict(SSE="11100111110011", SZSE="11100111110011")
        frozen = {k:f.seal([k,CAL[0],CAL[-1],m]) for k,m in masks.items()}
        self.assertTrue(f.lock_calendar(CAL,CAL[0],CAL[-1],masks,frozen))
        for i in range(len(CAL)):
            with self.assertRaisesRegex(ValueError, "session_mismatch"):
                f.lock_calendar(CAL[:i]+CAL[i+1:],CAL[0],CAL[-1],masks,frozen)
        with self.assertRaisesRegex(ValueError, "mask_replaced"):
            f.lock_calendar(CAL,CAL[0],CAL[-1],dict(masks,SSE="0"*14),frozen)

    def test_first_completion(self):
        early = f.Disposition("issuer","n1",DOC.published,A.reviewed,"other_completion")
        later = f.Disposition("issuer","n2",B.reviewed,B.reviewed,"eligible")
        ids = ["n1","n2"]
        self.assertEqual(f.reserve([later,early],ids,CLOSE,c.checked_stamp),{})
        self.assertEqual(f.reserve([later,replace(early,outcome="not_completion")],
                                   ids,CLOSE,c.checked_stamp),{"issuer":"n2"})
        for invalid in ([later], [later,replace(early,outcome="pending")],
                        [later,replace(early,public=B.reviewed,reviewed=B.reviewed)],
                        [later,replace(early,reviewed="2030-01-04T15:01:00+08:00")]):
            with self.assertRaises(ValueError):
                f.reserve(invalid,ids,CLOSE,c.checked_stamp)


class Wiring(unittest.TestCase):
    def test_synthetic_join(self):
        from datetime import date,timedelta
        start = date(2029,12,3)
        last = date.fromisoformat(CAL[-1])
        dates = [start+timedelta(days=i) for i in range((last-start).days+1)]
        days = [d.isoformat() for d in dates if d.weekday()<5]
        mask = "".join("1" if d.weekday()<5 else "0" for d in dates)
        lo, hi = start.isoformat(), last.isoformat()
        masks = dict(SSE=mask,SZSE=mask)
        hashes = {k:f.seal([k,lo,hi,m]) for k,m in masks.items()}
        row = f.Disposition("permanent",DOC.notice,DOC.published,B.reviewed,"eligible")
        i = days.index(CLOSE[:10])
        args = dict(engine=c,doc=DOC,reviews=[A,B],activation="2029-12-03T08:00:00+08:00",
                    version_through=CLOSE, issuer_id="permanent",rows=[row],
                    inventory_keys=[DOC.notice],calendar=days,start=lo,end=hi,masks=masks,
                    frozen=hashes,members=[EVENT,PEER],
                    reconciled=dict(originals=1,review_required=False,venue_days=64),
                    lookback=days[i-19:i+1])
        result = f.prepare_pair(**args)
        self.assertEqual(result["pair_count"],1)
        self.assertFalse(result["eligible_for_returns"])
        for patch in [dict(rows=[replace(row,reviewed=A.reviewed)]),dict(lookback=[]),
                      dict(calendar=days[:i]+days[i+1:]),dict(reconciled={}),
                      dict(rows=[replace(row,outcome="other_completion")])]:
            with self.assertRaises(ValueError):
                f.prepare_pair(**dict(args,**patch))
