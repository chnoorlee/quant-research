from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate14 as g


def census(n):
    return {f"ID{i:02}": dict(doi=f"10.1234/x{i}", mechanism=f"m{i}", sign=1,
                eligible=True, sample_end="2000-12", first_public="2006-09",
                publication="2007-12", original=True, orientation_verified=True,
                novel=True, prior_clear=True, primary_sources=True) for i in range(n)}


class Gate(unittest.TestCase):
    def test_policy(self):
        b=g.budget()
        self.assertEqual((b["registered"],b["denominator"],b["strict_raw_p"]),(61,69,"1/1380"))
        self.assertTrue(g.budget(2)["halt"])
        self.assertEqual(g.budget(2)["denominator"],70)
        with self.assertRaises(ValueError):
            g.budget(False)

    def test_windows(self):
        self.assertEqual([w["months"] for w in g.design()["windows"]],[80,56,56])
        self.assertEqual(g.design()["minimum_cells"],4080)

    def test_threshold(self):
        for n in [19,20,21]:
            x=census(n)
            r=g.reconcile(x,x,list(x))
            self.assertEqual(r["minimum_met"],n>=20)
            self.assertIs(r["return_access"],False)

    def test_transitive(self):
        a=census(21)
        a["ID01"]["doi"]=a["ID00"]["doi"]
        a["ID02"]["mechanism"]=a["ID01"]["mechanism"]
        r=g.reconcile(a,a,list(a))
        self.assertEqual(len(r["provisional"]),19)
        self.assertIn("ID00",r["provisional"])
        self.assertFalse(r["minimum_met"])

    def test_independent_veto(self):
        for k in ["sample_end","first_public","publication"]:
            a=census(20)
            a["ID00"][k]="2008-01"
            self.assertFalse(g.reconcile(a,a,list(a))["minimum_met"])

    def test_mismatch(self):
        a,b=census(20),census(20)
        b["ID00"]["sign"]=-1
        self.assertFalse(g.reconcile(a,b,list(a))["minimum_met"])
        b.pop("ID00")
        with self.assertRaises(ValueError):
            g.reconcile(a,b,list(a))

    def test_missing_proof(self):
        for key in ["original","orientation_verified","novel","prior_clear","primary_sources"]:
            a=census(20)
            a["ID00"][key]=1
            self.assertFalse(g.reconcile(a,a,list(a))["minimum_met"])

    def test_disallowed_bool_sign(self):
        a,b=census(20),census(20)
        b["ID00"]["sign"]=True
        self.assertFalse(g.reconcile(a,b,list(a))["minimum_met"])

    def test_ambiguity(self):
        a=census(20)
        a["id00"]=a.pop("ID01")
        with self.assertRaises(ValueError):
            g.reconcile(a,a,list(a))

    def test_upper_bound(self):
        self.assertTrue(g.upper_bound(19,100)["insufficient"])
        self.assertIs(g.upper_bound(100,99)["return_access"],False)
        with self.assertRaises(ValueError):
            g.upper_bound(True,0)


if __name__=="__main__":
    unittest.main()
