"""Synthetic and pinned metadata tests only."""
import unittest
from pathlib import Path
import sys
import json
import numpy as np

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
try:
    import group16 as g
    import metadata16
    import synthetic16
finally:
    sys.path.pop(0)


class GroupReview(unittest.TestCase):
    def setUp(self):
        self.p=g.fictional_plan()
        self.x=synthetic16.artificial(self.p,0.)
        self.kw=dict(columns=self.p.ids,months=g.MONTHS,unit='decimal_simple',
                     expected_digest=self.p.digest)

    def test_transitive_and_singleton(self):
        p=g.make_plan(tuple('ABCD'),[('A','C'),('B','C')])
        self.assertEqual(p.groups,(tuple('ABC'),('D',)))
        self.assertEqual(sum(p.grouped[:3]),g.F(1,2))
        self.assertEqual(p.grouped[-1],g.F(1,2))

    def test_graph_rejects(self):
        for ids,edges in [('AA',[]),('Aa',[]),('BA',[]),('AB',[('A','A')]),
                          ('AB',[('A','C')]),('AB',[('A','B'),('B','A')])]:
            with self.assertRaises(g.Stop):
                g.make_plan(tuple(ids),edges)

    def test_same_weight_stop(self):
        d=tuple(f'F{i:02d}' for i in range(40))
        plan=g.make_plan(d,zip(d[::2],d[1::2]))
        self.assertIn('identical_weights',g.gates(plan))
        self.assertIsNone(g.structure(plan)['toy_break_even_correlation'])

    def test_low_effective_and_few_groups(self):
        ids=tuple(f'X{i:02d}' for i in range(40))
        stops=g.gates(g.make_plan(ids,[(ids[0],v) for v in ids[1:30]]))
        for why in ['low_effective_groups','few_groups','few_multis']:
            self.assertIn(why,stops)

    def test_frozen_graph(self):
        result=metadata16.derive()
        self.assertEqual(json.loads(json.dumps(result)),json.loads((ROOT/'graph.json').read_text()))
        self.assertEqual(result['structure']['groups'],76)
        self.assertEqual(result['structure']['columns'],138)
        self.assertNotIn('AOP',[r[0] for r in result['exact_weights']])
        self.assertFalse(result['permission'])
        self.assertEqual(result['stops'],[])

    def test_hard_stop_precedes_input(self):
        class Forbidden:
            def __getattribute__(self,key):
                raise AssertionError('touched input')
        p=g.make_plan(tuple('ABC'),[])
        with self.assertRaisesRegex(g.Stop,'STOP_PRIOR_FULL_MACHINE_QC'):
            g.evaluate(Forbidden(),p,**self.kw)

    def test_calendar_unit_lock(self):
        for change in [dict(columns=self.p.ids[::-1]),dict(months=g.MONTHS[:-1]),
                       dict(months=g.MONTHS[:-1]+g.MONTHS[:1]),dict(unit='percent'),
                       dict(expected_digest='')]:
            with self.assertRaises(g.Stop):
                g.evaluate(self.x,self.p,**(self.kw|change))

    def test_bad_matrix(self):
        for x in [self.x[:-1],np.ma.array(self.x),np.zeros_like(self.x),self.x.astype(int)]:
            with self.assertRaises(g.Stop):
                g.evaluate(x,self.p,**self.kw)
        for bad in [np.nan,np.inf,-np.inf]:
            self.x[0,0]=bad
            with self.assertRaises(g.Stop):
                g.evaluate(self.x,self.p,**self.kw)

    def test_lag_and_cost(self):
        x=np.array([[.1,-.2],[.4,-.2],[1.,2.]])
        raw,net,l1=g.settle(x,(g.F(1,4),g.F(3,4)),25)
        np.testing.assert_allclose(l1,[1.,.175,1.25])
        np.testing.assert_allclose(raw-net,.01/12+.0025*l1)

    def test_independent_windows(self):
        before=g.evaluate(self.x,self.p,**self.kw)['windows']
        self.x[:96]*=4
        after=g.evaluate(self.x,self.p,**self.kw)['windows']
        self.assertEqual(before['late'],after['late'])
        self.assertEqual([v['n'] for v in before.values()],[204,96,108])

    def test_covariance_identities(self):
        self.assertEqual(g.gates(self.p),[])
        rows=synthetic16.check()['cases']
        for case,ref in zip(rows,[35/32,1,25/28]):
            w=case['synthetic']['windows']['full']
            self.assertAlmostEqual(w['gross_ratio'],ref)
            self.assertEqual(w['gross_ratio'],w['net_ratios']['0'])
        self.assertIn('full_0',rows[1]['synthetic']['veto'])

    def test_matrix_reference(self):
        v=np.cov(self.x,rowvar=False)
        a,b=[np.array(w,float) for w in (self.p.grouped,self.p.base)]
        self.assertAlmostEqual(g.window(self.x,self.p)['gross_ratio'],(a@v@a)/(b@v@b))
