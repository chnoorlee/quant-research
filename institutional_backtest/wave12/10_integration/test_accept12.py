"""Regression checks for ledger and diagnostics integrity."""
import unittest
import json
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accept12 import HERE, load, report, revisions, verify, blocked


class Independent(unittest.TestCase):
    def test_cross_check(self):
        self.assertEqual(report(), load(HERE/"global_ledger.json"))

    def test_reject_fabricated_metrics(self):
        for k, v in (("net_excess", 0), ("performance", {}), ("alpha_found", 0),
                     ("observed_prospective_slots", False), ("p_value", .001)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                blocked({"status":"blocked", k:v})

    def test_vintage_drift(self):
        rows = load(verify()["05"]/"audit.json")["rows"]
        bad = deepcopy(rows)
        bad[1]["history_tenths"][-1] = 999
        self.assertNotEqual(revisions(rows), revisions(bad))
        with self.assertRaises(ValueError):
            revisions(rows[1:])

    def test_all_hypotheses_retained(self):
        r = report()
        self.assertEqual((r["new"], r["total"], r["denominator"]), (8, 58, 59))
        self.assertEqual(r["budget_halt"], ["02"])
        self.assertEqual(len(r["markets"]["US"]), 6)
        self.assertEqual(len(r["markets"]["CN"]), 2)
        self.assertFalse(any(t["economic_test"] for m in r["markets"].values() for t in m))
