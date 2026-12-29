"""Only generated inputs. No external data."""
from pathlib import Path
import importlib.util
import unittest
import numpy as np

spec=importlib.util.spec_from_file_location('w14_math',Path(__file__).with_name('reversal.py'))
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class SyntheticOnly(unittest.TestCase):
    def setUp(self):
        ids=tuple(f'SYN_{i:02d}' for i in range(23))
        self.kw=dict(pool=ids,columns=ids,unit='decimal',months=r.MONTHS,reserved=1,actual=1)
        self.x=np.random.default_rng(1401).normal(0,.01,(204,23))

    def test_splits_and_iut(self):
        result=r.compute(self.x,**self.kw)
        s=list(result['splits'].values())
        self.assertEqual([i['n'] for i in s],[80,56,56])
        self.assertEqual(result['raw_p'],max(i['hac']['p'] for i in s))
        self.assertFalse(result['capital_authorized'])

    def test_no_cross_boundary(self):
        s=r.compute(self.x,**self.kw)['splits']
        self.x[:84]*=-1
        other=r.compute(self.x,**self.kw)['splits']
        self.assertEqual(s['validation'],other['validation'])
        self.assertEqual(s['historical_veto'],other['historical_veto'])

    def test_worst_floor_and_tie(self):
        x=np.ones((5,23))
        x[:,:3]=-1
        x[:3,3]=[.07,.13,0]
        x[:3,4]=[.20,0,0]
        w=r.targets(x)[0]
        np.testing.assert_array_equal(w[:4],np.full(4,.25))
        self.assertEqual(w[4:].sum(),0)

    def test_skip_recent_and_future(self):
        before=r.targets(self.x)
        self.x[3:]*=-1000
        after=r.targets(self.x)
        np.testing.assert_array_equal(before[0],after[0])
        self.assertFalse(np.array_equal(before[1],after[1]))

    def test_arithmetic_not_geometric(self):
        x=np.zeros((5,20))
        x[:,:3]=-.8
        x[:3,3]=[-.6,.7,0]
        x[:3,4]=[-.01,0,0]
        self.assertEqual(r.targets(x)[0,4],.25)

    def test_open_switch_close(self):
        net,t=r.settle(np.zeros((2,2)),np.eye(2),10)
        np.testing.assert_allclose(t,[1,3])
        np.testing.assert_allclose(net,[-.001-.01/12,-.003-.01/12])
        for bp in r.COSTS:
            net,t=r.settle(np.zeros((1,2)),np.array([[.5,.5]]),bp)
            self.assertAlmostEqual(net[0],-2*bp/1e4-.01/12)
            self.assertEqual(t[0],2)

    def test_first_drawdown(self):
        self.assertAlmostEqual(r.stats(np.array([-.3,.5]),np.ones(2))['max_drawdown'],.3)

    def test_hac_independent_matrix(self):
        for n in (56,80):
            x=self.x[:n,0]
            h=np.arange(n)
            kernel=np.maximum(0,1-abs(h[:,None]-h)/7)
            se=np.sqrt((x-x.mean())@kernel@(x-x.mean()))/n
            self.assertAlmostEqual(r.hac6(x)['se'],se,places=14)
            self.assertAlmostEqual(r.hac6(x)['p']+r.hac6(-x)['p'],1)

    def test_constant_hac(self):
        with self.assertRaises(r.Blocked):
            r.hac6(np.ones(56))

    def test_family_boundary(self):
        for n in (69,76):
            self.assertFalse(r.adjustments(.05/n,[],1,n)['strict_pass'])
            self.assertTrue(r.adjustments(.049/n,[],1,n)['strict_pass'])
        self.assertAlmostEqual(r.adjustments(.02,[.01,.9],3,71)['bh'],.03)

    def test_pool_calendar_and_budget(self):
        ids=self.kw['pool']
        for change in [dict(pool=ids[:19]),dict(pool=ids[:-1]+ids[:1]),dict(columns=ids[::-1]),
                       dict(months=r.MONTHS[:-1]+r.MONTHS[:1]),dict(unit='unknown'),
                       dict(actual=2),dict(reserved=True),dict(actual=0)]:
            with self.subTest(change=list(change)), self.assertRaises(r.Blocked):
                r.preflight(**(self.kw|change))

    def test_warmup_missing_and_mask(self):
        for invalid in [np.nan,np.inf,-np.inf]:
            self.x[3,0]=invalid
            with self.assertRaises(r.Blocked):
                r.compute(self.x,**self.kw)
        with self.assertRaises(r.Blocked):
            r.compute(np.ma.array(np.zeros_like(self.x)),**self.kw)

    def test_unit_conversion(self):
        a=r.compute(self.x,**self.kw)
        b=r.compute(self.x*100,**(self.kw|dict(unit='percent')))
        self.assertAlmostEqual(a['raw_p'],b['raw_p'],places=13)

    def test_shape_and_solvency(self):
        with self.assertRaises(r.Blocked):
            r.compute(self.x[1:],**self.kw)
        with self.assertRaises(r.Blocked):
            r.settle(-np.ones((1,1)),np.ones((1,1)),0)
