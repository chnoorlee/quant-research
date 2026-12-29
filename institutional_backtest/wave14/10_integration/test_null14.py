"""Cross-check finite-sample calculations and the submitted synthetic kernel."""
import json
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from gate14 import HOME, budget, policy, pinned, ALIAS, ENGINE
from gaussian14 import spectrum, bracket
from null_size14 import score, lower_bound


class NullChecks(unittest.TestCase):
    def test_intercept(self):
        x = np.random.default_rng(100).normal(size=(11,56))
        _, z = score(x)
        ix = np.arange(56)
        K = np.maximum(1-np.abs(ix[:,None]-ix)/7,0)
        for v,t in zip(x,z,strict=True):
            e = v-v.mean()
            self.assertAlmostEqual(v.sum()/np.sqrt(e@K@e),t,places=12)

    def test_trace(self):
        for n in (56,80):
            calculated = 1-1/n-2*sum((1-j/7)*(n-j) for j in range(1,7))/n**2
            self.assertAlmostEqual(calculated,sum(spectrum(n)),places=12)

    def test_brackets(self):
        frozen=json.loads((HOME/"analytic.json").read_bytes())
        for row in frozen["brackets"]:
            x=bracket(row["n"],4096)
            self.assertLess(x["left"],row["left"])
            self.assertGreater(x["right"],row["right"])
            self.assertLess(row["right"]-row["left"],1e-6)
            j=lower_bound(row["n"],budget()["z"])
            self.assertGreater(row["left"],j)
            self.assertGreater(j,1/1380)

    def test_noise(self):
        sim=json.loads((HOME/"calibration.json").read_bytes())
        theory=json.loads((HOME/"analytic.json").read_bytes())
        for i,n in enumerate((80,56,56)):
            p=next(r["left"] for r in theory["brackets"] if r["n"]==n)
            self.assertLess(abs(sim["hac_counts"][i]/sim["rows"]-p),
                            4*np.sqrt(p*(1-p)/sim["rows"]))

    def test_invalid_denominator(self):
        with self.assertRaises(ValueError):
            score(np.zeros((1,56)))


class EngineChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent=HOME.parent
        if not (parent/"01_osap_reversal_engine").is_dir():
            parent=HOME.parents[3]/"01_osap_reversal_engine"/"institutional_backtest/wave14"
        folder=parent/"01_osap_reversal_engine"
        doc=json.loads(pinned(folder/"preregistration.json",ENGINE))
        spec=policy()
        old=json.loads(pinned(HOME/"initial_engine.json",ALIAS))
        old["candidate_id"]=spec["candidate_id"]
        for key in ("required_sha256","segments","hypothesis","economic","primary","cost","direction"):
            if old[key]!=doc[key]:
                raise ValueError("registration drift")
        if doc["required_sha256"]!=spec["file_sha256"] or doc["segments"]!=spec["sample"]:
            raise ValueError("file or segment drift")
        sys.path.insert(0,str(folder))
        try:
            import reversal as engine
            cls.engine=engine
        finally:
            sys.path.pop(0)

    def test_identity(self):
        self.assertEqual(self.engine.CANDIDATE,policy()["candidate_id"])
        self.assertEqual(self.engine.COSTS,(0,10,25,50))

    def test_randomized_direct(self):
        panel=np.random.default_rng(193).integers(-100,101,size=(84,23))
        weights=self.engine.targets(panel)
        for t in range(4,len(panel)):
            ranked=sorted(range(23),key=lambda j:(sum(panel[t-k,j] for k in (2,3,4)),j))
            self.assertEqual(set(np.flatnonzero(weights[t-4])),set(ranked[:4]))
        self.assertTrue(np.all(weights[weights>0]==.25))

    def test_independent_null(self):
        x=np.random.default_rng(5678).standard_normal((10,80))
        _,z=score(x)
        for v,expected in zip(x,z,strict=True):
            self.assertAlmostEqual(self.engine.hac6(v)["z"],expected,places=11)
