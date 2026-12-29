"""Independent scalar and linear-algebra checks. No empirical input."""
import importlib.util
from pathlib import Path
from math import comb
import json
import unittest
import numpy as np
from scipy import stats

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('cal15',ROOT/'calibration.py')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Calibration(unittest.TestCase):
    def test_exact_tail(self):
        for blocks in (10,11,14,20,56,80):
            k=m.sign_cut(blocks)
            mass=lambda start:sum(comb(blocks,i) for i in range(start,blocks+1))
            self.assertLess(1380*mass(k),2**blocks)
            self.assertGreaterEqual(1380*mass(k-1),2**blocks)
        self.assertEqual(m.sign_cut(10),11)
        self.assertEqual(m.sign_cut(11),11)

    def test_scalar_statistics(self):
        # Force slow independent implementations on small artificial series.
        for n in (56,80):
            a=np.random.default_rng(n).standard_normal((12,n))
            h=m.reject(a)
            j=np.arange(n)
            K=np.maximum(1-np.abs(j[:,None]-j)/7,0)
            for i,x in enumerate(a):
                for p,shift in enumerate(m.SHIFTS):
                    y=x+shift
                    u=y-y.mean()
                    z=y.sum()/np.sqrt(u@K@u)
                    pos=sum(sum(y[k:k+4])>0 for k in range(0,n,4))
                    expected=[stats.norm.sf(z)<m.ALPHA,
                              stats.ttest_1samp(y,0,alternative='greater').pvalue<m.ALPHA,
                              stats.binom.sf(pos-1,n//4,.5)<m.ALPHA,
                              3/(3+n*max(0,y.mean())**2)<m.ALPHA/2]
                    np.testing.assert_array_equal(h[:,p,i],expected)

    def test_gaussian_control(self):
        for n,ref in [(56,.005256),(80,.003460)]:
            g=m.gaussian(n)
            self.assertAlmostEqual(g['hac6'],ref,delta=1e-6)
            self.assertAlmostEqual(g['size']['student'],1/1380,places=12)
            self.assertLess(g['size']['sign4'],1/1380)

    def test_intervals(self):
        self.assertEqual(m.FAMILY,864)
        self.assertAlmostEqual(m.interval(0)['hi'],1-m.TAIL**(1/m.N))
        self.assertEqual(m.interval(m.N)['hi'],1)
        for k in [1,25,100,30000]:
            r=m.interval(k)
            self.assertAlmostEqual(stats.binom.cdf(k,m.N,r['hi']),m.TAIL,places=11)
            self.assertAlmostEqual(stats.binom.sf(k-1,m.N,r['lo']),m.TAIL,places=11)

    def test_boundary(self):
        with self.assertRaises(ValueError):
            m.reject(np.ones((5,56)))
        with self.assertRaises(ValueError):
            m.reject(np.ones((5,55)))
        with self.assertRaises(ValueError):
            m.reject(np.full((3,56),np.nan))

    def test_reproducibility(self):
        for model in m.MODELS:
            def gen(seed):
                return m.generate(np.random.default_rng(seed),model,m.WINDOWS[0],10)
            a,b,c=gen(1),gen(1),gen(2)
            for x,y,z in zip(a,b,c):
                np.testing.assert_array_equal(x,y)
                self.assertFalse(np.array_equal(y,z))

    def test_saved_counts(self):
        r=json.loads((ROOT/'results.json').read_text())
        count=0
        for experiment in r['experiments']:
            for cell in experiment['cells'].values():
                for h in cell.values():
                    count+=len(h)
                    for i in range(1,4):
                        self.assertLessEqual(h['all_zero']['hits'],h[f'null{i}']['hits'])
                        self.assertLessEqual(h[f'null{i}']['hits'],h[f'single{i}']['hits'])
                    self.assertLessEqual(h['power25']['hits'],h['power50']['hits'])
                    for v in h.values():
                        self.assertAlmostEqual(v['hi'],m.interval(v['hits'])['hi'])
                        self.assertAlmostEqual(v['lo'],m.interval(v['hits'])['lo'])
        self.assertEqual(count,m.FAMILY)

    def test_skew_closed_form(self):
        # Sum of four unit exponentials has Gamma(4,1) law, hence P(block>0)=F(4).
        q=stats.gamma.cdf(4,a=4)
        r=json.loads((ROOT/'results.json').read_text())
        for exp in r['experiments']:
            for i,n in enumerate(exp['summary']['lengths']):
                exact=stats.binom.sf(m.sign_cut(n//4)-1,n//4,q)
                for seed in m.SEEDS:
                    cell=exp['cells'][str(seed)+'/skew']['sign4']['single'+str(i+1)]
                    self.assertLessEqual(cell['lo'],exact)
                    self.assertLessEqual(exact,cell['hi'])

    def test_precision_budget(self):
        n=int(np.floor(np.log(m.TAIL)/np.log1p(-m.ALPHA)))+1
        self.assertLess(1-m.TAIL**(1/n),m.ALPHA)
        self.assertGreaterEqual(1-m.TAIL**(1/(n-1)),m.ALPHA)
        self.assertEqual(n,14417)
        self.assertTrue(np.isfinite(m.gaussian(56)['size_cantelli_log10']))
