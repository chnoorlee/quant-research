"""Offline tests using synthetic flags and public audit evidence only."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from datetime import date

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import eia_audit as ea


class EiaTests(unittest.TestCase):
    def test_missing(self):
        self.assertFalse(ea.diagnostic([1,0]*26)['sample_pass'])
        self.assertFalse(ea.diagnostic([1]*53)['sample_pass'])

    def test_clustered(self):
        self.assertLess(ea.diagnostic([1]*26+[0]*27)['effective'],10)

    def test_summary(self):
        text = ('Data for Week Ended: December 27, 2024 Release Date: January 2, 2025 '
                'commercial crude oil inventories (excluding those in the Strategic Petroleum Reserve) '
                'decreased by 2 million barrels')
        table = 'Commercial (Excluding SPR)1 .... 400.0 402.0 -2.0\n'
        for s, ok in [(text,True),(text.replace('decreased','increased'),False)]:
            with patch.object(ea.subprocess,'check_output',side_effect=[s,table*2,'']):
                self.assertEqual(ea.extract('fixture',date(2025,1,2),ea.START)['summary_match'],ok)
        with patch.object(ea.subprocess,'check_output',return_value=text):
            with self.assertRaises(ValueError):
                ea.extract('fixture',date(2025,1,3),ea.START)

    def test_offline_replay(self):
        audit = json.loads((ROOT/'audit.json').read_text())
        rows = audit['rows']
        self.assertEqual(len(rows),53)
        for i,r in enumerate(rows):
            self.assertEqual(str(ea.START+i*ea.WEEK),r['week'])
            self.assertTrue(r['summary_match'] and r['latest_match'])
            if i:
                self.assertEqual(r['prior'],rows[i-1]['current'])
        flags = [int(r['delta']<0) for r in rows]
        self.assertAlmostEqual(ea.diagnostic(flags)['effective'],37.159592393884914)
        self.assertFalse(audit['performance_allowed'])
        self.assertEqual(sum(r['mod'][:10]>r['release'] for r in rows),9)
