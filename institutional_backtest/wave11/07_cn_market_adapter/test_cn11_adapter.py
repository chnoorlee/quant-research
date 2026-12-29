import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from decimal import Decimal

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import cn11 as a
sys.path.pop(0)


def example():
    cfg = json.loads((HERE/"mapping.example.json").read_text())
    dates = ["2024-01-02","2024-01-03","2024-01-04"]
    sid = "000000.XSHE"
    rows = []
    for i,d in enumerate(dates):
        t = d+"T08:00:00+08:00"
        rows.append(dict(sid=sid,day=d,board="GEM",member="1",state="active",
            published=t,vintage=t,known=t,raw_open="10",raw_close="10",lower="8",
            upper="12",rule="bounded",action="clear",cash_ps="0",ratio="1",
            terminal="",signal=dates[i-1] if i else "",qty=["0","100","-100"][i],
            lot="100",commission="0.0003",minimum="5",transfer="0.00001",stamp="0.0005",
            auction="10" if i else "",award=["","100","-100"][i],
            receipt=str(i)*64 if i else "",member_known=dates[max(i-1,0)]+"T14:00:00+08:00"))
    return cfg,dict(calendar=[dict(day=d,open_day="1") for d in dates],
                    universe=[dict(sid=sid,listed=dates[0],delisted="")],panel=rows)


def encode(cfg,tables):
    blobs = {"mapping.json":json.dumps(cfg).encode()}
    for k,rows in tables.items():
        lines = [",".join(cfg[k].values())]+[",".join(r[x] for x in cfg[k]) for r in rows]
        blobs[k+".csv"] = ("\n".join(lines)+"\n").encode()
    return blobs


class Controls(unittest.TestCase):
    def setUp(self):
        self.cfg,self.rows = example()
        self.buy = self.rows["panel"][1]

    def run_local(self):
        return a.audit(encode(self.cfg,self.rows))["counts"]

    def test_match(self):
        self.assertEqual(self.run_local()["matched_fields_only"],2)
        rates = list(map(Decimal,["0.0003","5","0.00001","0.0005"]))
        self.assertEqual(a.cost(1000,True,rates),Decimal("5.51"))

    def test_gap(self):
        self.rows["panel"].pop(1)
        with self.assertRaises(ValueError):
            self.run_local()

    def test_mapping(self):
        self.cfg["panel"]["raw_open"] = self.cfg["panel"]["raw_close"]
        with self.assertRaises(ValueError):
            self.run_local()

    def test_placeholder(self):
        for key in ("member_known","known","published","vintage"):
            self.setUp()
            self.buy[key] = "2024-01-02T00:00:00+08:00"
            with self.assertRaises(ValueError):
                self.run_local()

    def test_member_late(self):
        self.buy["member_known"] = self.buy["known"]
        self.assertIn("late_member",self.run_local())

    def test_version(self):
        self.buy["vintage"] = "2024-01-04T08:00:00+08:00"
        self.assertIn("late_version",self.run_local())

    def test_reuse(self):
        self.buy["receipt"] = "2"*64
        with self.assertRaises(ValueError):
            self.run_local()

    def test_terminal(self):
        self.rows["universe"][0]["delisted"]="2024-01-04"
        self.rows["panel"][-1].update(state="delisted",qty="0",receipt="",award="",auction="",signal="")
        self.assertIn("missing_terminal",self.run_local())

    def test_blockers(self):
        for reason,values in [
            ("missing_award",dict(receipt="")),("rights_review",dict(ratio="2")),
            ("t1_or_short",dict(qty="-100")),("limit",dict(upper="10")),
            ("halt",dict(state="halt",raw_open="",receipt="",award="",auction="")),
            ("outside_universe",dict(member="0")),("unsupported_band",dict(rule="unknown")),
            ("not_next_open",dict(signal="2024-01-03"))]:
            self.setUp()
            self.buy.update(values)
            self.assertIn(reason,self.run_local())

    def test_missing_evidence(self):
        for field, reason in [("known","missing_version"),("member_known","missing_member_clock"),
                              ("cash_ps","rights_review"),("stamp","missing_rates"),
                              ("upper","unsupported_band")]:
            self.setUp()
            self.buy[field]=""
            self.assertIn(reason,self.run_local())

    def test_calendar(self):
        self.rows["calendar"].pop(1)
        with self.assertRaises(ValueError):
            self.run_local()

    def test_bad_price(self):
        self.buy["raw_open"]="12.01"
        with self.assertRaises(ValueError):
            self.run_local()

    def test_memory_only(self):
        self.assertFalse(hasattr(a, "_main"))
        blobs = encode(self.cfg, self.rows)
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            first = a.audit(blobs)
            self.assertEqual(first, a.audit(blobs))
            with self.assertRaises(ValueError):
                a.audit(blobs | {"panel.csv": b"synthetic_private"})
        self.assertEqual(buf.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
