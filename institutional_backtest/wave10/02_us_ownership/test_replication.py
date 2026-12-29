"""Synthetic unit fixtures only."""
import unittest
from collections import Counter
from decimal import Decimal
from form4_audit import register, describe, clusters, prior


class FormCoverage(unittest.TestCase):
    def test_amendment_and_duplicate(self):
        row = dict(ACCESSION_NUMBER='0000000001-25-123456', ISSUERCIK='001',
                   FILING_DATE='31-DEC-2025',DOCUMENT_TYPE='4',ISSUERTRADINGSYMBOL='A')
        seen, counts = {}, Counter()
        self.assertTrue(register(row,seen,counts))
        self.assertIsNone(register(row,seen,counts))
        self.assertIsNone(register(dict(row,DOCUMENT_TYPE='4/A'),seen,counts))
        self.assertIsNone(register(dict(row,FILING_DATE='01-JAN-2026'),seen,counts))
        self.assertEqual(counts,{'repeated_accession':1,'amendments':1})
        with self.assertRaises(ValueError):
            register(dict(row,ISSUERCIK='002'),seen,counts)

    def test_shared_cooldown(self):
        filings = [('1',d,Decimal(x),str(d)) for d,x in
                   [(0,'.05'),(0,'.06'),(1,'.03'),(20,'.05')]]
        events = list(prior.schedule(filings,list(range(50)),Counter()))
        self.assertEqual(events,[('1',2,22,False,'0'),('1',22,42,True,'20')])

    def test_cluster(self):
        events = [('a',1),('a',2),('b',1)]
        self.assertEqual(clusters(events)['inverse_hhi'],1.8)
        self.assertEqual(clusters(events)['entry_days'],2)
        self.assertIsNone(clusters([])['inverse_hhi'])

    def test_short_calendar(self):
        with self.assertRaises(ValueError):
            describe([('1',0,Decimal('.01'),'x')],list(range(22)))

    def test_evidence(self):
        import json
        from pathlib import Path
        data = json.loads(Path(__file__).with_name('results.json').read_text())
        self.assertIsNone(data['performance'])
        self.assertFalse(data['issuer_gate'])
        self.assertEqual(data['extended_19617']['matched'],data['timestamp_check']['19617']['absent'])
        for group in ('census','panel'):
            g = data[group]
            self.assertEqual(g['sales'],sum(g['removals'].values())+g['baseline']['events'])
            self.assertEqual(sum(g['candidate_entry_months'].values()),g['candidate']['events'])
