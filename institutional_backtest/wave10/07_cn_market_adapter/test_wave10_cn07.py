"""All fills below use explicitly synthetic inputs."""
from dataclasses import replace
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate10 import CAL, Evidence, run, old, FEES, audit

S = "601211.XSHG"
A = Evidence(S, CAL[1], CAL[1]+"T09:14:59+08:00", "a"*64, True, False, True,
             "9","11","10",100,"b"*64)
B = replace(A,date=CAL[2],allocation=-100,auction_hash="c"*64)
BUY = [(CAL[0],100)]


def check(r):
    return run(S,[r],BUY)["decisions"][CAL[1]]


class Regression(unittest.TestCase):
    def test_before_after(self):
        bar = dict(date=CAL[1],listed=True,halted=False,action_clear=True,
                   band="bounded", lower="9",upper="11",raw_open="10")
        legacy = old.replay(S,list(CAL),[bar],BUY,FEES,slip_bp=10)
        self.assertEqual(legacy["events"][0]["status"],"fill")
        self.assertEqual(check(replace(A,allocation=None)), "unproven_allocation")

    def test_fee_oracle(self):
        r = run(S,[A,B],BUY+[(CAL[1],-100)])
        self.assertEqual([x["cost"] for x in r["events"]],["6.01","6.51"])
        self.assertEqual(r["cash"],"999987.48")
        self.assertFalse(r["frozen"])

    def test_clock(self):
        for stamp in [None,CAL[1]+"T09:15:00+08:00",CAL[2]+"T08:00:00+08:00",CAL[1]]:
            self.assertEqual(check(replace(A,known=stamp)),"unverified_asof")

    def test_veto(self):
        for args in [dict(halted=True),dict(lower=None),dict(listed=False),
                     dict(action_clear=None),dict(raw_open="11"),dict(auction_hash=None),
                     dict(allocation=50),dict(allocation=-100),dict(source_hash=None)]:
            self.assertNotEqual(check(replace(A,**args)),"fill")

    def test_no_short(self):
        r = run(S,[B],[(CAL[1],-100)])
        self.assertEqual(r["decisions"][CAL[2]],"no_short")

    def test_no_reuse_same_day(self):
        with self.assertRaises(ValueError):
            run(S,[A],BUY+[(CAL[0],-100)])

    def test_holiday_and_gap(self):
        r = run(S,[B],BUY)
        self.assertEqual(r["decisions"],{CAL[1]:"unverified_asof"})
        self.assertTrue(run(S,[A],BUY)["frozen"])
        with self.assertRaises(ValueError):
            run(S,[A],[("2024-10-01",100)])

    def test_identity(self):
        for rows in [[A,A],[replace(A,symbol="600837.XSHG")]]:
            with self.assertRaises(ValueError):
                run(S,rows,BUY)

    def test_evidence(self):
        self.assertEqual(audit()["complete_days"],0)

    def test_reused_auction(self):
        with self.assertRaises(ValueError):
            run(S,[A,replace(B,auction_hash=A.auction_hash)],BUY+[(CAL[1],-100)])
