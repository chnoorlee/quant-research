import json
from pathlib import Path
import unittest

from cn07 import replay
from demo import rows, DAYS


class Execution(unittest.TestCase):
    def setUp(self):
        self.x = json.loads(Path(__file__).with_name("fixture.json").read_text())
        self.a, self.b = self.x["sessions"]

    def events(self):
        return replay(**self.x)["events"]

    def test_settlement(self):
        log = self.events()
        self.assertEqual([e["status"] for e in log], ["fill", "T+1", "fill"])
        self.assertEqual(log[-1]["cash"], "999989.48")
        self.assertEqual(log[-1]["shares"], 0)
        self.assertEqual(log[0]["date"], DAYS[1])

    def test_short(self):
        self.x["orders"] = [[DAYS[0], -100]]
        self.assertEqual(self.events()[0]["status"], "no_short")

    def test_unknown(self):
        for field, value, reason in [
            ("listed", False, "inactive"), ("halted", True, "halt"),
            ("halted", None, "unknown_status_or_action"),
            ("band", "unknown", "unknown_limit"), ("raw_open", None, "missing_open"),
            ("raw_open", "13", "inconsistent_limit"), ("raw_open", "12", "limit"),
            ("raw_open", "11.50", "fill")]:
            old = self.a[field]
            self.a[field] = value
            self.assertEqual(self.events()[0]["status"], reason)
            self.a[field] = old

    def test_drop(self):
        self.b.update(band="bounded", lower="10", upper="12")
        self.assertEqual(self.events()[-1]["status"], "limit")

    def test_no_roll(self):
        self.x["sessions"].pop(0)
        self.assertEqual(self.events()[0]["status"], "missing_session")
        self.assertEqual(self.events()[-1]["status"], "no_short")

    def test_inventory(self):
        for field in ("listed", "action_clear"):
            self.b[field] = False
            r = replay(**self.x)
            self.assertTrue(r["frozen"])
            self.assertEqual(r["shares"], 100)
            self.assertEqual(r["events"][-1]["status"], "unresolved_inventory")
            self.b[field] = True

    def test_fee_date(self):
        self.x["calendar"] = ["2023-08-23", "2023-08-24", "2023-08-25"]
        self.a["date"], self.b["date"] = self.x["calendar"][1:]
        self.x["orders"] = [["2023-08-23",100],["2023-08-24",-100]]
        self.assertEqual(self.events()[-1]["cost"], "6.01")
        self.b["date"] = self.x["calendar"][-1] = "2023-08-28"
        self.assertEqual(self.events()[-1]["cost"], "5.51")
        self.x["fees"] = {}
        self.assertEqual(self.events()[0]["status"], "unknown_fee")

    def test_slippage_cash(self):
        self.x["slip_bp"] = 25
        self.assertEqual(self.events()[0]["cost"], "7.51")
        self.x["cash"] = "1005.01"
        self.assertEqual(self.events()[0]["status"], "cash")

    def test_schema(self):
        for kw in [dict(symbol="600519"), dict(calendar=DAYS[::-1]),
                   dict(orders=[[DAYS[-1],100]]), dict(orders=[[DAYS[0],10]]),
                   dict(sessions=[self.a,self.a])]:
            with self.assertRaises(ValueError):
                replay(**(self.x | kw))

    def test_bad_source(self):
        with self.assertRaises(ValueError):
            rows(b'{"code":0,"data":{"sh600519":{"day":[]}}}', "day")
