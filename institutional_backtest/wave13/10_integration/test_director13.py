"""Offline negative controls. No real stocks or actual receipts used."""
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import director13 as d
import agenda13 as a


class Director(unittest.TestCase):
    def test_family(self):
        x = d.family([None, .001], 9)
        self.assertEqual((x["total_counted"], x["supervisor_floor"], x["denominator"]), (60,64,68))
        self.assertEqual(x["tests"][1]["bh"], .009)
        self.assertEqual(x["tests"][1]["bonferroni"], .068)
        self.assertEqual(x["tests"][0]["bonferroni"], 1)
        self.assertIsNone(x["tests"][0]["raw"])

    def test_budget(self):
        self.assertTrue(d.family([None]*6)["overflow"])
        for x in [True, float("nan"), float("inf"), "0.01"]:
            with self.assertRaises(ValueError):
                d.family([x])

    def test_no_upgrade(self):
        self.assertEqual(d.classify(True,"aggregate",True),"aggregate_history")
        self.assertEqual(d.classify(False,"single_stock",True),"feasibility")
        self.assertEqual(d.classify(True,"synthetic"),"test_only")
        self.assertEqual(d.classify(True,"single_stock"),"execution_blocked")

    def test_clocks(self):
        rows = json.loads((d.HOME/"agenda.json").read_bytes())["windows"]
        self.assertEqual(len(rows),71)
        first = rows[0]
        self.assertEqual(first["target_beijing"],"2027-01-07T04:35:00+08:00")
        t = datetime.fromisoformat(first["end_utc"])
        self.assertEqual(a.upcoming(rows,t)["CFTC"]["step"],"2")
        self.assertEqual(a.upcoming(rows,t-timedelta(microseconds=1))["CFTC"]["step"],"1")
        self.assertFalse(a.upcoming(rows,t)["BLS_CPI"]["review_window_open"])

    def test_cftc_column_mapping(self):
        # Synthetic row with two parent-checked gross/net pairs. No price or trade.
        sys.path.insert(0,str(d.HOME.parents[1]/"wave12/04_us_finra_structure"))
        import schema12 as s
        header = ["field"+str(i) for i in range(129)]
        for i,v in s.NAMES.items():
            header[i] = v
        row = [""]*129
        row[:5] = [s.MARKET,"261221","2026-12-21",s.CODE,"CME"]
        row[7], row[126] = "1", s.CODE
        row[101:105] = ["9.5","27.8","40","50"]
        row[105:107] = ["9.3","27.0"]
        spread = next(iter(s.check_rows(iter([header,row])).values()))[0]
        self.assertEqual(spread,Decimal("-18.3"))
        self.assertNotEqual(spread,Decimal("-17.7"))
        header[101] = "Concentration-Net"
        with self.assertRaises(ValueError):
            s.check_rows(iter([header,row]))

    def test_no_fake_summary(self):
        with self.assertRaises(ValueError):
            d.contrast(dict(n=324),323,68)
        with self.assertRaises(ValueError):
            d.close(True,1.0)
        with self.assertRaises(ValueError):
            d.close(float("inf"),float("inf"))


if __name__ == "__main__":
    unittest.main()
