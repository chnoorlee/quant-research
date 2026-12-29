"""Boundary fixtures are synthetic bibliographic records only."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent


def local(name):
    spec=importlib.util.spec_from_file_location('w14_b_'+name,ROOT/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b=local('review_b')
source=local('sources')


class ReviewTests(unittest.TestCase):
    def test_joint_cutoff(self):
        self.assertTrue(b.timing('2000-01','2005-06','2007-12'))
        self.assertFalse(b.timing('2007-12','2007-12','2007-12','2008-12'))
        for i in range(3):
            v=['2006-11']*3
            v[i]='2008-01'
            self.assertFalse(b.timing(*v))

    def test_precision(self):
        for v in ['2007','2007-13','2007-00','2007-1',None]:
            with self.assertRaises(ValueError):
                b.month(v)

    def test_ascii(self):
        rows=json.loads((ROOT/'metadata.json').read_text())['metadata']
        b.check_order(rows)
        for malformed in [rows[1:],rows[::-1],rows[1:]+rows[-1:], [['ＡＭ']]+rows[1:]]:
            with self.assertRaises(ValueError):
                b.check_order(malformed)

    def test_transitive(self):
        records={'a':{'doi':'10.999/test'},'AA':{'mechanism_id':'m'},
                 'Z':{'doi':'https://doi.org/10.999/Test','mechanism_id':'m'},'z':{}}
        self.assertEqual(b.leaders(records),dict(a='AA',AA='AA',Z='AA',z='z'))
        self.assertTrue(b.blockers(records['AA']))

    def test_sign_and_no_inferred_date(self):
        record=dict(doi='10.999/test',doi_original_confirmed=True,original_sign=-1,osap_sign=-1,
                    mechanism_id='M',distinct_from_old=True,exact_definition=True)
        for key in ('sample_end','publication','first_public'):
            record[key]='2007-12'
            record[key+'_citation']='fixture'
        self.assertFalse(b.blockers(record))
        for key,value in [('first_public','2007'),('original_sign',1),('original_sign',True),
                          ('sample_end_citation',None),('distinct_from_old',False),('exact_definition',False)]:
            self.assertTrue(b.blockers(dict(record,**{key:value})))

    def test_range_fails_before_network(self):
        with patch.object(source.urllib.request,'urlopen',side_effect=AssertionError):
            with self.assertRaises(ValueError):
                source.read_span((0,source.SIZE))
        self.assertTrue(set(source.ALLOWED).isdisjoint({'Return','T-Stat','Evidence Summary','Notes'}))

    def test_replay(self):
        result=b.audit()
        self.assertEqual(result,json.loads((ROOT/'decisions.json').read_text()))
        self.assertEqual((result['year_excluded'],result['unresolved']),(73,139))
        self.assertFalse(result['eligible'])
        for entry in result['records'].values():
            if entry['state']=='BLOCKED':
                self.assertIn('first_public',entry['gaps'])
