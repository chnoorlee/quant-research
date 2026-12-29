"""Independent numerical and mutation controls. No acquisition or return-series files."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accept13 import verify, read
from director13 import aggregate


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        role = verify()["01"]
        cls.summary = read(role,"results.json")
        cls.budget = read(role,"budget.json")
        sys.path.insert(0,str(role))
        try:
            import research as candidate
            cls.candidate = candidate
        finally:
            sys.path.pop(0)

    def test_hac_sandwich(self):
        # A full Bartlett kernel matrix and least squares instead of a lag loop.
        rng = np.random.default_rng(1313)
        b,m,e = rng.standard_normal((3,143))
        y = .1+.25*b+.5*m+e
        x = np.column_stack([np.ones(len(y)),b,m])
        beta = np.linalg.lstsq(x,y,rcond=None)[0]
        scores = x*(y-x@beta)[:,None]
        distances = np.abs(np.subtract.outer(np.arange(len(y)),np.arange(len(y))))
        kernel = np.maximum(1-distances/7,0)
        bread = np.linalg.inv(x.T@x)
        cov = bread@scores.T@kernel@scores@bread
        actual = self.candidate.hac(y,b,m)
        self.assertAlmostEqual(actual["t"],beta[0]/np.sqrt(cov[0,0]),places=11)
        self.assertAlmostEqual(actual["intercept_ann"],12*beta[0],places=11)

    def test_terminal_turnover(self):
        x = np.zeros((42,4))
        w = np.eye(4)[[0,0,1,1,3]]
        pnl,turnover = self.candidate.overlay(x,w,25)
        np.testing.assert_equal(turnover,[1,0,2,0,3])
        self.assertAlmostEqual(sum(pnl),-5*.01/12-6*.0025)

    def test_dropped_veto(self):
        data = deepcopy(self.summary)
        data["primary"]["segments"]["validation"]["vetoes"].remove("risk")
        with self.assertRaises(ValueError):
            aggregate(data,self.budget)

    def test_changed_stress_cost(self):
        data = deepcopy(self.summary)
        data["primary"]["segments"]["development"]["costs"]["25"]["equal"]["annual_L1"]=0
        with self.assertRaises(ValueError):
            aggregate(data,self.budget)

    def test_weaker_floor(self):
        with self.assertRaises(ValueError):
            aggregate(self.summary,dict(self.budget,global_denominator_floor=64))
