import hashlib
import sys
import unittest
from pathlib import Path
from datetime import date, timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cn12 as c
from inspect12 import features
sys.path.pop(0)


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def fixture(year=2027):
    # Synthetic weekdays only. Not the actual SSE holiday calendar.
    start=date(year,1,1)
    days=[start+timedelta(days=i) for i in range(40)]
    calendar=[dict(day=d.isoformat(),open=d.weekday()<5) for d in days]
    event=dict(issuer="mock",plan_id="P",stage="first_actual",purpose="cancel_only",
               repurchased=1,paid_fen=1234,method="central_bid",board="SSE_MAIN_A",
               age=120,risk=False,regime="ordinary",first_version=True,conflict=False,
               hashes={k:digest(k) for k in c.EVIDENCE})
    for k,h in [("plan_known",9),("published",10),("version",11),("captured",12),("universe_known",13)]:
        event[k]=f"{year}-01-08T{h:02d}:00:00+08:00"
    event.update(filing_day=f"{year}-01-08",actual_at=f"{year}-01-08T09:38:00+08:00",phase="continuous")
    return event,calendar


def receipt(day):
    return dict(day=str(day),observed_at=f"{day}T09:25:00+08:00",receipt=digest(str(day)),status_digest=digest("s"),
                status_known=f"{day}T09:14:00+08:00",actions="clear",
                residual_cancelled=True,state="regular",source="opening_auction",
                lower=900,upper=1100,auction_fen=1000,award=100)


class Gate(unittest.TestCase):
    def setUp(self):
        self.e,self.cal=fixture()

    def test_weekend(self):
        self.assertEqual(c.window(self.e,self.cal),tuple(date(2027,1,i) for i in (8,11,18)))

    def test_strict_latency(self):
        self.e["captured"]="2027-01-08T14:00:00+08:00"
        self.assertEqual(c.window(self.e,self.cal)[0],date(2027,1,11))
        self.e["captured"]="2027-01-08T13:59:59+08:00"
        self.assertEqual(c.window(self.e,self.cal)[0],date(2027,1,8))

    def test_reject(self):
        for k,v in [("conflict",True),("stage","result"),("risk",1),("purpose","mixed"),
                    ("age",119),("repurchased",True),("paid_fen",0),("first_version",False),
                    ("published","2027-01-08"),("captured","2027-01-08T10:15:00+08:00"),
                    ("universe_known","2027-01-08T15:00:00+08:00"),("hashes",{})]:
            with self.subTest(k=k):
                self.assertIsInstance(c.window(dict(self.e,**{k:v}),self.cal),str)

    def test_calendar(self):
        self.assertEqual(c.window(self.e,self.cal[:12]),"right_truncated")
        del self.cal[11]
        self.assertEqual(c.window(self.e,self.cal),"missing_or_invalid")

    def test_embargo(self):
        e,cal=fixture(2028)
        e.update({k:e[k].replace("01-08","01-03") for k in
                  ["plan_known","published","version","captured","universe_known","actual_at","filing_day"]})
        self.assertEqual(c.window(e,cal),"embargo")

    def test_allocation(self):
        d=date(2027,1,11)
        r=receipt(d)
        for k,v in [("source","daily"),("award",True),("award",101),("auction_fen",1100),
                    ("actions","delist"),("residual_cancelled",False),("receipt","")]:
            self.assertIsNone(c.allocation(dict(r,**{k:v}),"buy",100,d))
        self.assertEqual(c.allocation(dict(r,award=17),"buy",100,d),17)
        self.assertEqual(c.allocation(dict(r,award=0,state="halt",auction_fen=None),"buy",100,d),0)

    def test_fee(self):
        self.assertEqual(c.cost_fen(100000,"buy"),551)
        self.assertEqual(c.cost_fen(100000,"sell"),601)
        self.assertEqual(c.cost_fen(2000000,"buy",0),1020)

    def test_real(self):
        r=c.report()
        self.assertEqual((r["first_id_matches_before"],r["first_id_matches_after"]),(2,1))
        self.assertIsNone(r["p_value"])
        self.assertFalse(r["alpha_found"])

    def test_body_citation(self):
        s="公告编号：2025-009"+"甲"*110+"公告编号：2024-085"
        self.assertFalse(features(s)["first_id"])
        self.assertTrue(features(s)["cites_first"])


def path():
    e,cal=fixture()
    rows={}
    for n,side,amount in [(11,"buy",80),(18,"sell",35),(19,"sell",0),(20,"sell",45)]:
        day=date(2027,1,n)
        rows[str(day)]=dict(receipt(day),issuer=e["issuer"],plan_id=e["plan_id"],side=side,award=amount)
    e["holding_states"]={x["day"]:dict(state="regular",action="clear",hash=digest(x["day"]+"state"))
                          for x in cal if x["open"]}
    return e,cal,rows


class Inventory(unittest.TestCase):
    def test_partial(self):
        e,cal,r=path()
        out=c.audit_batch([(e,r)],cal)[0]
        self.assertEqual(out["end"],date(2027,1,20))
        self.assertGreater(out["fee_fen"][0],1500)
        self.assertFalse(out["zero_fill"])

    def test_zero(self):
        e,cal,r=path()
        key=min(r)
        batch=[(e,{key:dict(r[key],award=0)})]
        self.assertTrue(c.audit_batch(batch,cal)[0]["zero_fill"])

    def test_duplicate(self):
        e,cal,r=path()
        self.assertEqual(c.audit_batch([(e,r),(e,r)],cal),"duplicate_plan")
        r[max(r)]["receipt"]=r[min(r)]["receipt"]
        self.assertEqual(c.audit_batch([(e,r)],cal),"duplicate_receipt")

    def test_missing_and_actions(self):
        e,cal,r=path()
        r[max(r)]["actions"]="split"
        self.assertEqual(c.audit_batch([(e,r)],cal),"invalid_allocation")
        del r[max(r)]
        self.assertEqual(c.audit_batch([(e,r)],cal),"missing_receipt")

    def test_overlap(self):
        e,cal,r=path()
        e2=dict(e,plan_id="P2")
        r2={k:dict(v,plan_id="P2",receipt=digest(k+"P2")) for k,v in r.items()}
        self.assertEqual(c.audit_batch([(e,r),(e2,r2)],cal),"overlap")

    def test_cross_year(self):
        e,_=fixture()
        for k in ("published","version","captured","universe_known","plan_known","actual_at","filing_day"):
            e[k]=e[k].replace("01-08","12-29")
        days=[date(2027,12,25)+timedelta(days=n) for n in range(22)]
        self.assertEqual(c.window(e,[dict(day=str(d),open=d.weekday()<5) for d in days]),"purge")

    def test_midhold(self):
        e,cal,r=path()
        for value in ("delist",None,dict(state="regular",action="dividend",hash=digest("div"))):
            e["holding_states"]["2027-01-13"]=value
            self.assertEqual(c.audit_batch([(e,r)],cal),"unresolved_holding_state")


class Inference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import inference12
        cls.module=inference12
        sys.path.pop(0)

    def test_constant(self):
        with self.assertRaises(ValueError):
            self.module.probability([0]*60)

    def test_missing(self):
        row=dict(issuer="mock",plan_id="A",signal=date(2027,1,4),end=date(2027,1,12),
                 base=None,stress25=0)
        with self.assertRaises(ValueError):
            self.module.split([row],2027,51)
        with self.assertRaises(ValueError):
            self.module.split([],2027,50)

    def test_cluster(self):
        rows=[dict(issuer=str(n),plan_id="A",signal=date(2027,1,4),end=date(2027,1,12),
                   base=0,stress25=0) for n in range(120)]
        result=self.module.split(rows,2027,51)
        self.assertEqual(result["dates"],1)
        self.assertEqual(result["status"],"insufficient")

    def test_synthetic_null(self):
        # Synthetic, not an empirical result. Moving blocks of ten cancel exactly.
        self.assertEqual(self.module.probability([-1,1]*30),1.0)

    def test_negative(self):
        rows=[dict(issuer=str(n),plan_id="A",signal=date(2027,1,4)+timedelta(days=n),
                   end=date(2027,1,12)+timedelta(days=n),base=-n,stress25=-n-1) for n in range(61)]
        self.assertEqual(self.module.split(rows,2027,51)["status"],"reject")


class Conflicts(unittest.TestCase):
    def test_dates(self):
        e,cal,r=path()
        e["filing_day"]="2027-01-10"
        self.assertEqual(c.audit_batch([(e,r)],cal),"execution_time")
        e["filing_day"]="2027-01-08"
        e["actual_at"]="2027-01-08T10:01:00+08:00"
        self.assertEqual(c.audit_batch([(e,r)],cal),"execution_time")

    def test_auction_time(self):
        e,cal,r=path()
        r[min(r)]["observed_at"]="2027-01-11T15:00:00+08:00"
        self.assertEqual(c.audit_batch([(e,r)],cal),"invalid_allocation")
