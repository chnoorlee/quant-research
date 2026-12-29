import sys
import unittest
from decimal import Decimal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import calendar_probe as cp
import source12 as s
from grid12 import reconcile, expected_grid
sys.path.pop(0)


class Audit(unittest.TestCase):
    def setUp(self):
        self.events = s.read("events.json")
        self.docs = s.read("calendar_evidence.json")
        self.codes = self.events["XBSE"]["exception"]
        self.days = s.schedule(self.docs["XBSE"],cp.SOURCES["XBSE"]["calendar"])

    def test_original_failure(self):
        before = s.read("first_pass.json")["XSHE"]
        self.assertEqual(before["error"],"ValueError")
        self.assertEqual(before["sha256"],self.docs["XSHE"]["sha256"])
        text = "2025年1月1日（<i>星期三</i>）休市" + "".join(
            f"{a}月{b}日至{c}月{d}日休市" for a,b,c,d in self.docs["XSHE"]["closures"][1:])
        self.assertEqual(cp.ranges(text),self.docs["XSHE"]["closures"])

    def test_no_shell(self):
        with self.assertRaises(ValueError):
            cp.ranges("2025年休市安排")

    def test_schedule(self):
        for v in s.VENUES:
            days = s.schedule(self.docs[v],cp.SOURCES[v]["calendar"])
            self.assertEqual(len(days),243)
            self.assertEqual(s.next_session(days,"2025-01-27"),"2025-02-05")
            self.assertNotIn("2025-01-26",days)
            self.assertIsNone(s.next_session(days,"2025-12-31"))

    def test_wrong_calendar(self):
        with self.assertRaises(ValueError):
            s.schedule(self.docs["XBSE"],cp.SOURCES["XSHE"]["calendar"])

    def test_shifted_notice(self):
        self.docs["XBSE"]["closures"][-1][-1] = 7
        with self.assertRaises(ValueError):
            s.schedule(self.docs["XBSE"],cp.SOURCES["XBSE"]["calendar"])

    def test_code_carry_synthetic(self):
        self.assertEqual(s.settled([("2025-09-30","839680",100),
                                   ("2025-10-09","920680",100)],
                                   "2025-10-09",self.days,self.codes),100)

    def test_code_retrofit(self):
        with self.assertRaises(ValueError):
            s.settled([("2025-09-30","920680",100)],"2025-10-09",self.days,self.codes)

    def test_no_holiday_lot(self):
        with self.assertRaises(ValueError):
            s.settled([("2025-10-08","839680",100)],"2025-10-09",self.days,self.codes)

    def test_intraday(self):
        e = self.events["XSHG"]["exception"]
        for t, expected in [("09:25","unknown"),("09:32","halt"),
                            ("09:41","halt"),("09:42","unknown")]:
            self.assertEqual(s.halt_at(e,t),expected)

    def test_open_halt(self):
        e = self.events["XSHE"]["exception"]
        self.assertEqual(s.halt_at(e,"09:25"),"halt")
        self.assertEqual(s.halt_at(e,"10:30"),"unknown")

    def test_fees(self):
        self.assertEqual(s.fee_component("1.25",True),0)
        self.assertEqual(s.fee_component("0.341",False),Decimal("0.341"))
        with self.assertRaises(ValueError):
            s.fee_component("1.25",None)

    def test_no_proxy(self):
        r = s.audit()
        self.assertIsNone(r["returns"])
        self.assertFalse(r["execution_eligible"])
        for x in r["venues"].values():
            self.assertIsNone(x["coverage"])
            self.assertIsNone(x["terminal_cash"])
            self.assertIn("auction_allocation",x["gaps"])

    def test_exit_confirmation_is_late(self):
        e = s.audit()["venues"]["XSHE"]
        self.assertTrue(e["retrospective_match"])
        self.assertEqual(e["earliest_confirmation_use"],"2025-07-14")

    def test_exit_event_is_not_cash(self):
        r = s.audit()["venues"]
        self.assertTrue(r["XBSE"]["right_censored"])
        self.assertEqual(r["XSHG"]["sessions_between_phase_and_removal"],1)
        self.assertEqual(r["XBSE"]["phase_sessions"],15)

    def test_removal_not_price_row(self):
        # Synthetic identity and synthetic listing date, announced removal.
        days, exits = expected_grid(self.days,[("fixture","2025-12-29","2025-12-31")])
        self.assertEqual(len(days),2)
        self.assertEqual(exits,{("fixture","2025-12-31")})
        self.assertFalse(days & exits)

    def test_duplicate_substitution(self):
        keys = [("A","2025-01-02"),("B","2025-01-02")]
        result = reconcile(keys, [keys[0],keys[0]])
        self.assertEqual(result["duplicates"],1)
        self.assertEqual(result["coverage"],0.5)
        self.assertFalse(result["exact"])

    def test_no_denominator(self):
        self.assertIsNone(reconcile(None,[])["coverage"])
        self.assertFalse(reconcile([],[])["exact"])

    def test_superset(self):
        r = reconcile([1,2],[1,2,3])
        self.assertEqual(r["coverage"],1)
        self.assertFalse(r["exact"])

    def test_exit_on_closed_day(self):
        _, exits = expected_grid(self.days,[("fixture","2024-12-30","2025-01-01"),
                                           ("other","2025-01-02",None)])
        self.assertEqual(exits,{("fixture","2025-01-01")})

    def test_pre_switch_halt(self):
        b = s.audit()["venues"]["XBSE"]
        self.assertEqual(b["retrospective_halt_sessions"],10)
        self.assertEqual(b["earliest_resumption_notice_use"],"2025-07-31")
