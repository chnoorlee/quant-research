"""Synthetic cutoff tests and metadata replay. No market inputs."""
import importlib.util
import unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location('audit_b15',Path(__file__).with_name('audit_b15.py'))
a=importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class ReviewB(unittest.TestCase):
    def test_precision(self):
        self.assertEqual(a.last_possible('2000-02'),'2000-02-29')
        self.assertEqual(a.last_possible('1900-02'),'1900-02-28')
        self.assertEqual(a.last_possible('2007'),'2007-12-31')
        self.assertEqual(a.last_possible('2005-11-10'),'2005-11-10')
        for bad in ['2007-2','2007-13','20070201','1900-02-29',False]:
            with self.assertRaises(ValueError):
                a.last_possible(bad)

    def test_publisher_precision(self):
        self.assertEqual(a.publisher_marker('First published: June 1992'),'1992-06')
        self.assertEqual(a.publisher_marker('First published: 16 March 2007'),'2007-03-16')
        self.assertIsNone(a.publisher_marker(None))
        with self.assertRaises(ValueError):
            a.publisher_marker('Received: 16 March 2007')

    def test_full_months(self):
        self.assertEqual(a.complete_months('2007-12-31'),12)
        self.assertEqual(a.complete_months('2008-01-01'),11)
        self.assertIsNone(a.complete_months(None))

    def test_no_imputation(self):
        record=a.bounds(2001,None,'2007-12')
        self.assertIsNone(record['exact_first_public'])
        self.assertEqual(record['sample_basis'],'dictionary_year_conditional')
        with self.assertRaises(ValueError):
            a.bounds(2001,None,'2007')

    def test_conflict(self):
        for args in [(2001,'2002-02','2003-01'),(2001,'2001-12','2001-11')]:
            with self.assertRaises(ValueError):
                a.bounds(*args)

    def test_membership(self):
        with self.assertRaises(ValueError):
            a.group_map({'x':['k'],'y':['k']})
        with self.assertRaises(ValueError):
            a.queue([['AM',1992,1990,1]]*139)

    def test_real_metadata(self):
        out=a.run()
        self.assertEqual(out,a.read('evidence.json'))
        rows=out['rows']
        self.assertEqual([x['id'] for x in rows[:6]],a.FIRST)
        rest=[x['id'] for x in rows[6:]]
        self.assertEqual(sorted(set(rest)),rest)
        self.assertEqual(len(rest),133)
        self.assertEqual(sum(bool(v['sample_end_month']) for v in rows),2)
        self.assertEqual(sum(bool(v['paper_public_upper']) for v in rows),5)
        self.assertEqual(sum(bool(v['conditional_lead_upper']) for v in rows),28)
        self.assertIsNone(rows[1]['paper_public_upper'])
        self.assertTrue(all(v['decision']=='BLOCKED' and not v['exact_first_public'] for v in rows))
        self.assertEqual(out['trials_added'],0)
