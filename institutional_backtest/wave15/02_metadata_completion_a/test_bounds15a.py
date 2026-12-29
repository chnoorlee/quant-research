import unittest
import sys
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bounds15a import bounds, month_end, full_months, read, run


class DateEvidence(unittest.TestCase):
    def test_month_end(self):
        self.assertEqual(month_end('2004-02'),date(2004,2,29))
        self.assertEqual(month_end('1900-02'),date(1900,2,28))
        with self.assertRaises(ValueError):
            month_end('2007-13')

    def test_strict_intervening(self):
        self.assertEqual(full_months(date(2007,12,31)),12)
        self.assertEqual(full_months(date(2008,1,1)),11)
        self.assertEqual(full_months(date(2009,1,1)),0)
        with self.assertRaises(ValueError):
            full_months(date(2007,12,1),date(2009,1,2))

    def test_early_online(self):
        fixture=dict(online='2005-11-10',issue='2005-12',paper_end='2001-12')
        out=bounds(fixture)
        self.assertEqual(out['paper_complete_months'],37)
        self.assertFalse(out['variant_time_gate'])
        self.assertIsNone(out['first_public_exact'])
        with self.assertRaises(ValueError):
            bounds(dict(fixture,paper_end='2006-01'))

    def test_issue_not_debut(self):
        out=bounds(dict(issue='1998-06',online=None,issue_conflict=True))
        self.assertIsNone(out['paper_public_upper'])
        self.assertIsNone(out['issue_month_end_if_timely'])

    def test_scope(self):
        result=run()
        self.assertEqual(result,read('decisions.json'))
        self.assertEqual(len({r[0] for r in result['queue']}),139)
        self.assertEqual(result['strict_eligible'],[])
        self.assertEqual(result['future_admissions'],[])
        self.assertEqual(result['new_trials'],0)
        self.assertEqual(result['priority']['AdExp']['paper_complete_months'],72)
