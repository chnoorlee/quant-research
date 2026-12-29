import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from review_a import isolated, load, review, verify_source


class MetadataTests(unittest.TestCase):
    def test_time(self):
        self.assertTrue(isolated('2007-12','2007-12-31','2007-12-31'))
        self.assertFalse(isolated('2007-12','2007-12-31','2007-12-31','2008-12'))
        self.assertFalse(isolated('2007-01','2008-01-01','2006-01-01'))
        self.assertFalse(isolated('2007-01',None,'2007-12-01'))
        with self.assertRaises(ValueError):
            isolated('2007-01','2007-12','2007-12-31')

    def test_coverage(self):
        a=review()
        self.assertEqual(a,load('decisions.json'))
        self.assertEqual(sum(r[1]=='YEAR_VETO' for r in a['rows']),73)
        self.assertEqual(len(a['rows']),212)
        self.assertEqual(a['eligible'],[])
        self.assertTrue(a['stop'])

    def test_dedup(self):
        d={k:r for k,_,r in review()['rows']}
        self.assertIn('overlap:Activism1',d['Activism2'])
        self.assertIn('overlap:AOP',d['AnalystValue'])
        self.assertIn('overlap:AbnormalAccruals',d['Accruals'])

    def test_unapproved_projection(self):
        with self.assertRaises(ValueError):
            verify_source([{'extra':0}]*331)
