import json
from math import sqrt, log, expm1
from itertools import product
import unittest
from scipy.stats import binom, norm
from oracle15 import HERE, policy, interval, checked
from family15 import AXES, SIZE, summarize


class Review(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((HERE/'oracle.json').read_text())

    def test_inheritance(self):
        s=policy()
        self.assertEqual((s['total'],s['denominator'],s['economic_candidates']),(61,69,0))
        self.assertIs(s['return_access'],False)
        with self.assertRaises(ValueError):
            checked(HERE/'freeze.json','0'*64)

    def test_boundary(self):
        for n in (32768,65536):
            q=.01/120
            self.assertAlmostEqual(interval(0,n,q)[1],-expm1(log(q)/n))
            self.assertEqual(interval(0,n,q)[0],0)
            self.assertEqual(interval(n,n,q)[1],1)
            for x in (1,39,n-1):
                l,h=interval(x,n,q)
                self.assertAlmostEqual(binom.sf(x-1,n,l),q,places=10)
                self.assertAlmostEqual(binom.cdf(x,n,h),q,places=10)

    def test_bad_inputs(self):
        for x,n,q in [(True,2,.01),(-1,2,.01),(3,2,.01),(0,0,.01),(1,1,float('nan'))]:
            with self.assertRaises(ValueError):
                interval(x,n,q)

    def test_resolution(self):
        k=self.data["min_draws_zero_hits"]
        self.assertLess(interval(0,k,.01/120)[1],SIZE)
        self.assertGreaterEqual(interval(0,k-1,.01/120)[1],SIZE)
        b=self.data["plus_one_min_B"]
        self.assertLess(1/(b+1),SIZE)
        self.assertGreaterEqual(1/b,SIZE)

    def test_analytic_minima(self):
        for row in self.data["minimum_months"]:
            for m,key in [(1,"necessary"),(3,"independent_iut")]:
                n=row[key]
                def power(t):
                    return norm.sf(norm.isf(1/row['divisor'])-row['effect']*sqrt(t/12))**m
                self.assertLess(power(n-1),.8)
                self.assertGreaterEqual(power(n),.8)

    def test_joint(self):
        for d in self.data['experiments']:
            rows=d['cells']
            self.assertEqual(len(rows),10)
            for i in range(3):
                self.assertLessEqual(rows[0]['hits'],rows[2*i+1]['hits'])
                self.assertLessEqual(rows[2*i+1]['hits'],rows[2*i+2]['hits'])
            for r in rows[7:]:
                self.assertLessEqual(r['theoretical'],r['ceiling'])
            self.assertFalse(d["qualified_oracle_only"])

    def test_family(self):
        for role,axes in AXES.items():
            rows=[(k,0 if k[-1]<7 else 65000,65536) for k in product(*(range(n) for n in axes))]
            rows=[(k,min(x,32768),32768) if role=='06' and k[0]==0 else (k,x,n)
                  for k,x,n in rows]
            rows[0]=(rows[0][0],500,rows[0][2])
            result=summarize(role,rows)
            self.assertEqual(result['groups'][0]['violations'],1)
            self.assertFalse(result['groups'][0]['size_pass'])
            self.assertTrue(result['groups'][1]['size_pass'])
            self.assertIs(result['groups'][1]['power_pass'],True if role=='01' else None)
            self.assertAlmostEqual(len(rows)*2*result['tail'],.02)
            for bad in ([],[rows[0]]*2,[((False,0,0,0,0),0,65536)],[(rows[0][0],0,10)]):
                with self.assertRaises(ValueError):
                    summarize(role,bad)
