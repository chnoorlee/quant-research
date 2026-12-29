import json
from pathlib import Path
import sys
import unittest
from fractions import Fraction
sys.path.insert(0,str(Path(__file__).resolve().parent))
from grouping16 import read, build, components, derive, weights, screen
from challenge16 import diagnose, check_calendar


class FixedMetadata(unittest.TestCase):
    def test_deterministic(self):
        g=read('graph.json')
        self.assertEqual(g,json.loads(json.dumps(build(read('metadata.json'),read('policy.json')))))
        self.assertEqual(read('fragility.json'),json.loads(json.dumps(diagnose(g))))
        self.assertEqual(len(g['included'])+len(g['excluded']),212)
        self.assertFalse(set(g['included']) & set(g['excluded']))
        self.assertFalse(g['read_permitted'])

    def test_proxy(self):
        self.assertEqual(screen(2007,2006,'JF'),[])
        self.assertIn('year_after_2007',screen(2008,2006,'JF'))
        self.assertTrue(screen(2005,2006,'JF'))
        self.assertTrue(screen(2005,2000,'WP'))

    def test_schema(self):
        with self.assertRaises(ValueError):
            derive([{'unauthorized':None}])
        bad=read('metadata.json')
        bad[0][2]=2020
        with self.assertRaises(ValueError):
            build(bad,read('policy.json'))

    def test_disconnected_after_veto(self):
        self.assertEqual(components(['z','a'],[]),{'a':['a'],'z':['z']})
        self.assertEqual(components('zba',[('z','b',[]),('a','b',[])]),{'a':['a','b','z']})

    def test_equal_size_fails(self):
        w=weights({i:[str(i)+'a',str(i)+'b'] for i in range(30)})
        self.assertFalse(w['structural_pass'])
        self.assertEqual(w['tv'],0)
        with self.assertRaises(ValueError):
            weights({'a':['x'],'b':['x']})

    def test_edge_witness(self):
        g=read('graph.json')
        reasons={(a,b):r for a,b,r in g['edges']}
        self.assertIn('doi_family_lead',reasons['Activism1','Activism2'])
        self.assertEqual(reasons['CF','cfp'],['mechanism:cash-flow-price'])
        self.assertNotIn('AOP',g['included'])
        self.assertNotIn(('Beta','Coskewness'),reasons)
        self.assertNotIn(('CoskewACX','IdioVol3F'),reasons)

    def test_tamper(self):
        g=read('graph.json')
        g['weights']['AM'][1]='1/3'
        with self.assertRaises(ValueError):
            diagnose(g)

    def test_mass(self):
        g=read('graph.json')
        for v in g['groups'].values():
            self.assertEqual(sum(Fraction(g['weights'][k][1]) for k in v),Fraction(1,77))
        self.assertEqual(sum(Fraction(x[2]) for x in g['weights'].values()),0)

    def test_synthetic_calendar(self):
        g=read('graph.json')
        ids=list(g['included'])
        months=[f'2009-{m:02d}' for m in range(1,13)]
        check_calendar(2009,months,ids,g)
        for args in [(2008,months,ids),(2009,months[:-1],ids),(2009,months,ids[:-1]),
                     (2009,months,ids+[ids[0]]),(2009,months[::-1],ids)]:
            with self.assertRaises(ValueError):
                check_calendar(*args,g)
