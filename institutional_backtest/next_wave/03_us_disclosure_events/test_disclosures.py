"""Synthetic unit fixtures only, plus offline consistency of actual evidence."""
import json
import unittest
from pathlib import Path
import importlib.util

import pandas as pd

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("worker03study", root/'study.py')
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class DisclosureTests(unittest.TestCase):
    def test_clock(self):
        dates = pd.to_datetime(['2024-07-03', '2024-07-05', '2024-07-08'])
        self.assertEqual(s.signal(dates, '2024-07-03T16:00Z', '2024-07-03'), 0)
        self.assertEqual(s.signal(dates, '2024-07-03T16:01Z', '2024-07-03'), 1)
        self.assertEqual(s.signal(dates, '2024-07-05T20:01Z', '2024-07-05'), 2)
        self.assertEqual(s.signal(dates, '2024-07-05T14:00Z', '2024-07-08'), 2)
        with self.assertRaises(ValueError):
            s.signal(dates, '2024-07-05T14:00', '2024-07-05')

    def test_forms(self):
        days = pd.bdate_range('2024-01-03', periods=4)
        f = dict(accessionNumber=['a','a','b','c'], form=['8-K','8-K','8-K/A','8-K'],
                 items=['9.01, 2.02','2.02','2.02','12.02'],
                 acceptanceDateTime=days.strftime('%Y-%m-%dT20:00Z'),
                 filingDate=days.strftime('%Y-%m-%d'))
        self.assertEqual(s.classify(f,days), ({0,2,3},[0]))

    def test_no_forward_censor(self):
        days = pd.bdate_range('2024-01-03', periods=20)
        pairs, counts = s.match(days, {'A':({5,7,10},[5,7,10]),'B':({6},[]),'C':({0},[])})
        self.assertEqual(pairs, {5:(['A'],['B']),10:(['A'],['C'])})
        self.assertEqual(counts['overlaps'], 1)

    def test_fills(self):
        op = pd.DataFrame(10.,index=range(7),columns=['A','B','SPY','XLK'])
        vol = op.copy()
        op.loc[0,'A'], op.loc[6,'A'] = 1, 15
        self.assertEqual(s.contrast(op,vol,0,['A'],['B']),[.5,0,0,0])
        vol.loc[1,'A'] = 0
        with self.assertRaises(ValueError):
            s.contrast(op,vol,0,['A'],['B'])

    def test_hac_spacing(self):
        self.assertAlmostEqual(s.infer(pd.Series([1.,-1.],index=[0,11]))['se'],.5**.5)
        self.assertAlmostEqual(s.infer(pd.Series([1.,-1.],index=[0,1]))['se'],(1/22)**.5)

    def test_archived(self):
        r = json.loads((root/'evidence.json').read_text())['result']
        self.assertEqual(r['id'],s.PLAN['id'])
        self.assertEqual(r['status'],'rejected')
        for key in ('pooled','development','veto'):
            a = r[key]
            for b, value in a['net_minus_peer'].items():
                self.assertAlmostEqual(value,a['gross']['event']-a['gross']['peer']-2*int(b)/10000)
            self.assertLess(a['net_minus_peer']['10'],0)
