"""Synthetic dates and facts only for boundary tests. Aggregate check uses actual data."""
import importlib.util
from pathlib import Path
from datetime import date
import unittest
import json
from decimal import Decimal

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('sec_cohort',root/'sec_cohort.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
a = dict(form='10-K',fp='FY',period='20231231',accepted='2024-02-01 12:00:00',
         filed='20240201',adsh='a')
cut = date(2024,6,28)


class TestSEC(unittest.TestCase):
    def test_vintage(self):
        later = dict(a,adsh='b',filed='20240301')
        self.assertEqual(m.select([later,a],cut,True),a)

    def test_quarantine(self):
        change = dict(a,form='10-K/A',filed='20240401')
        self.assertIsNone(m.select([change,a],cut,True))
        self.assertEqual(m.select([change,a],date(2024,4,1),True),a)
        self.assertEqual(m.select([dict(change,period='20221231'),a],cut,True),a)

    def test_utc(self):
        self.assertIsNone(m.select([dict(a,accepted='2024-06-27 21:00:00')],cut,True))

    def test_missing(self):
        with self.assertRaises(ValueError):
            m.select([dict(a,accepted='')],cut,True)

    def test_stale(self):
        self.assertIsNone(m.select([a],date(2026,1,1),True))

    def test_facts(self):
        fields = dict(zip(m.TAGS,[{Decimal(10)},{Decimal(7)},{Decimal(100)}]))
        self.assertEqual(m.score(fields),Decimal('0.03'))
        fields[m.TAGS[0]].add(Decimal(11))
        self.assertIsNone(m.score(fields))
        self.assertIsNone(m.score({}))

    def test_gate(self):
        self.assertFalse(m.gate(1000,900))
        kw = dict(chain=True,listings=True,returns=True)
        self.assertTrue(m.gate(1000,800,**kw))
        self.assertFalse(m.gate(1000,799,**kw))
        self.assertFalse(m.gate(499,499,**kw))

    def test_reconciliation(self):
        before,after = [json.loads((root/f).read_text()) for f in ['round_b.json','audit.json']]
        self.assertIsNone(after['returns'])
        self.assertEqual(len(after['cohorts']),3)
        for b,c in zip(before['cohorts'],after['cohorts']):
            self.assertEqual(b['before_quarantine'],c['before_quarantine'])
            self.assertLessEqual(c['after_quarantine'],b['after_quarantine'])
            self.assertFalse(c['return_gate'])
            self.assertEqual(c['new_ciks'],sum(c.get(k,0) for k in
                ['no_visible_recent_original','quarantined','unscorable','after_quarantine']))
