import sys
import json
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bounds09 import bounds, report
from fetch09 import daily
from stability09 import parse
sys.path.pop(0)


class CN09(unittest.TestCase):
    def setUp(self):
        self.e = dict(code="600327", day="2024-12-02", source="opening_auction",
                      board="SSE_MAIN_A", actions="none", state="ordinary",
                      signal_at="2024-11-29T16:00:00+08:00",
                      status_at="2024-12-02T09:14:00+08:00",
                      match_at="2024-12-02T09:25:00+08:00",
                      lower=900,upper=1100,price=1000,shares=100000)
        for k in ("signal_hash","calendar_hash","status_hash","auction_hash"):
            self.e[k]="a"*64

    def check(self, expected, side="buy", **patch):
        limits,reason = bounds("600327",side,{**self.e,**patch})
        self.assertEqual(reason, expected)
        self.assertEqual(limits,[0,0] if expected in ("halt","outside_limit") else [0,100])

    def test_auction(self):
        self.check("outside_limit", price=1100)
        self.check("queue", price=1099)
        self.check("thin", shares=99999)
        self.check("proxy_only")

    def test_halt(self):
        self.check("halt",state="halt",price=None,shares=None)
        self.check("state",state="halt")

    def test_leak(self):
        self.check("timing",signal_at="2024-11-29T18:00:01+08:00")
        self.check("timing",status_at="2024-12-02T09:25:00+08:00")
        self.check("timing",match_at="2024-12-02T09:25:00")

    def test_lineage(self):
        for patch in [dict(auction_hash=""),dict(board="STAR"),dict(source="daily"),
                      dict(actions="delist"),dict(day="2024-12-03"),dict(code="600628")]:
            self.check("lineage",**patch)

    def test_exit(self):
        self.check("lineage","sell")
        self.e.update(day="2024-12-03",match_at="2024-12-03T09:25:00+08:00",
                      status_at="2024-12-03T09:12:00+08:00",held=100,bought="2024-12-03")
        self.check("inventory","sell")
        self.check("outside_limit","sell",bought="2024-12-02",price=900)

    def test_bad(self):
        self.check("units",price=1101)
        self.check("units",shares=True)
        self.check("units",price=1100.0)

    def test_duplicates(self):
        row=["2024-11-29","1.01","2.03"]
        with self.assertRaises(ValueError):
            parse(json.dumps([dict(status=0,hq=[row,row])]),[row[0]])
        with self.assertRaises(ValueError):
            daily("qq","600327",[row[0]],json.dumps(dict(data=dict(sh600327=dict(day=[row,row])))))

    def test_real(self):
        r=report()
        self.assertIsNone(r["returns"])
        self.assertEqual(len(r["rejected"]),3)
        for x in r["rejected"]:
            self.assertEqual(x["entry"][0],[0,100])
            self.assertEqual((x["daily"],x["stable"],x["sohu_matches"]),(3,3,3))

    def test_false_agreement(self):
        from bounds09 import verify
        a=json.loads(Path(__file__).with_name("stability.json").read_text())
        a["records"][0]["normalized_sha256"]="0"*64
        with self.assertRaises(ValueError):
            verify(a)
