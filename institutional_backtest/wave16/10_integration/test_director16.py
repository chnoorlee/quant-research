import copy
from fractions import Fraction as F
from itertools import product
import json
import unittest
from director16 import HERE, freeze, result, graph, stats, screen, unique, read
from envelope16 import bounds, report


class Checks(unittest.TestCase):
    def test_stop(self):
        d=result()
        self.assertEqual(d,json.loads((HERE/'global_ledger.json').read_text()))
        self.assertEqual((d['new'],d['total'],d['denominator']),(1,62,70))
        self.assertEqual((d['required_cells'],d['machine_unread_cells_certified']),(28152,0))
        self.assertFalse(d['return_access'] or d['alpha_found'])
        self.assertIsNone(d['performance'])

    def test_integrity(self):
        with self.assertRaises(ValueError):
            read(HERE/'preregistration.json','0'*64)
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}',object_pairs_hook=unique)

    def test_screen(self):
        _,docs,_,_=freeze()
        m=docs['metadata.json']['metadata']
        r=docs['evidence.json']['rows']
        self.assertEqual(screen(m,r)[1]['AOP'],'AOP_CHRONOLOGY')
        for col,value in ((0,m[1][0].lower()),(1,True),(3,True),(3,0)):
            bad=copy.deepcopy(m)
            bad[0][col]=value
            with self.assertRaises(ValueError):
                screen(bad,r)
        with self.assertRaises(ValueError):
            screen(m,r[:-1])

    def test_join(self):
        rows={name:dict(id=name,citation_key=key,doi=doi)
              for name,key,doi in [('D','z',None),('C','c','ABC'),('B','a','abc'),('A','a',None)]}
        groups,edges=graph(rows,[['C','D']])
        self.assertEqual(groups,[list("ABCD")])
        self.assertEqual(len(edges),3)
        for bad in (['D','E'],['A','A']):
            with self.assertRaises(ValueError):
                graph(rows,[bad])

    def test_no_identification(self):
        w=stats([[str(i)] for i in range(25)])
        self.assertEqual(w['tv'],0)
        self.assertFalse(w['structural_only'])
        self.assertEqual(bounds([3]*5),(1,1,None))
        for bad in ([['X'],['x']],[[]],[]):
            with self.assertRaises(ValueError):
                stats(bad)

    def test_weight_mass(self):
        d=result()
        w=d['metrics']
        self.assertTrue(w['structural_only'])
        for group in d['components']:
            self.assertEqual(sum(F(w['group_weights'][i]) for i in group),F(1,w['g']))
        self.assertEqual(len(d['edges']),115)

    def test_envelope(self):
        for sizes in ([1,2,2,5],[2,3,4,5],[1,1,3],[4,4],[1,1]):
            n,g=sum(sizes),len(sizes)
            values=[]
            for r in product([0,1],repeat=g):
                a=sum(F(1+(m-1)*u,g*g*m) for u,m in zip(r,sizes))
                b=sum(F(m*(1+(m-1)*u),n*n) for u,m in zip(r,sizes))
                values.append((a/b,F(9,10)*b-a))
            gain=max(v[1] for v in values)
            self.assertEqual(bounds(sizes),(min(values)[0],max(values)[0],
                             gain/(gain+F(1,10)) if gain>=0 else None))
        for bad in ([],[True],[1,0]):
            with self.assertRaises(ValueError):
                bounds(bad)

    def test_bound_receipt(self):
        self.assertEqual(report(),json.loads((HERE/'envelope.json').read_text()))
        lo,hi,c=report()['decimal']
        self.assertTrue(0<lo<.9<1<hi and 0<c<1)
