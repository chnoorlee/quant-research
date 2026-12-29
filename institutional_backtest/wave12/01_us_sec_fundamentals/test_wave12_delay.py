import importlib.util
from datetime import date
from pathlib import Path
import tempfile
import unittest
import json

ROOT=Path(__file__).resolve().parent


def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


d=load('delay')
custody=load('daily_receipt')


def filing(year,dd=10):
    return dict(period=f'{year}0630',accepted=f'{year}-09-{dd:02d} 12:00:00.0',
                filed=f'{year}09{dd:02d}',adsh=f'0000000001-{year%100:02d}-000001',
                form='10-K',fp='FY')


class TestDelay(unittest.TestCase):
    def setUp(self):
        self.prev=filing(2016,12)
        self.cur=filing(2017,10)
        self.events=[('10-K',d.day(r['filed']),r['adsh']) for r in (self.prev,self.cur)]

    def calc(self):
        return d.cohort(2017,{1:[self.prev]},{1:[self.cur]},{1:self.events})

    def test_direction(self):
        self.assertEqual(self.calc()['median_change_days'],2)

    def test_after_hours(self):
        self.cur['accepted']='2017-09-10 23:30:00'
        self.assertEqual(self.calc()['median_change_days'],1)

    def test_cut(self):
        self.cur['accepted']='2017-10-01 23:30:00'
        self.assertEqual(self.calc()['paired'],0)

    def test_amendment_quarantine(self):
        self.events.append(('10-K/A',date(2017,1,3),'amend'))
        self.assertEqual(self.calc()['rejects'],{'index_amendment':1})

    def test_future_never_changes_pairing(self):
        self.events.append(('10-K/A',date(2017,10,2),'amend'))
        self.events.append(('25-NSE',date(2017,12,5),'exit'))
        self.assertEqual(self.calc()['paired'],1)
        self.assertEqual(self.calc()['q4_form25_paired'],1)

    def test_accession_duplicate(self):
        self.events.append(self.events[0])
        self.assertEqual(self.calc()['rejects'],{'index_mismatch':1})

    def test_no_current_value_backfill(self):
        self.prev['period']='20170630'
        self.assertEqual(self.calc()['paired'],0)

    def test_old_exclusion(self):
        x=next(iter(d.OLD))
        self.assertEqual(d.cohort(2017,{x:[self.prev]},{x:[self.cur]})['denominator'],0)

    def test_real_reconciliation(self):
        b=json.loads((ROOT/'round_b.json').read_text())['cohorts']
        c=json.loads((ROOT/'audit.json').read_text())['cohorts']
        self.assertEqual([r['paired'] for r in c],[88,153])
        for old,new in zip(b,c,strict=True):
            self.assertEqual(old['denominator'],new['denominator'])
            self.assertEqual(old['paired']-new['paired'],new['rejects']['index_amendment'])
            self.assertEqual(new['paired']+sum(new['rejects'].values()),new['denominator'])
            self.assertFalse(new['numerical_gate'])

    def test_source_integrity(self):
        import hashlib
        records=[json.loads(s) for s in (ROOT/'sources.jsonl').read_text().splitlines()]
        self.assertEqual(len({r['url'] for r in records}),16)
        for r in records:
            self.assertEqual(r['status'],200)
            self.assertEqual(len(r['sha256']),64)
            path=ROOT/'.raw'/('extra' if r['supplement'] else '.')/r['name']
            if path.exists():
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),r['sha256'])


class TestReceipts(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'store'
        self.src=Path(tmp.name)/'master.20220103.idx'
        self.src.write_text('CIK|Company Name|Form Type|Date Filed|Filename\n'
            '1|SYNTHETIC|10-K|2022-01-03|edgar/data/1/0000000001-22-000001.txt\n')

    def test_correction_preserves_prior(self):
        first=custody.append(self.root,self.src)
        self.src.write_text(self.src.read_text().replace('10-K','10-K/A'))
        second=custody.append(self.root,self.src)
        self.assertNotEqual(first,second)
        self.assertEqual(custody.check(self.root)[0],second)
        (self.root/'00000001'/self.src.name).write_bytes(b'changed')
        with self.assertRaises(ValueError):
            custody.check(self.root)

    def test_no_double_count(self):
        custody.append(self.root,self.src)
        with self.assertRaises(ValueError):
            custody.append(self.root,self.src)

    def test_file_date(self):
        self.src.write_text(self.src.read_text().replace('2022-01-03','2022-01-04'))
        with self.assertRaises(ValueError):
            custody.append(self.root,self.src)

    def test_legacy_exact_repeat(self):
        lines=self.src.read_text().replace('Filename','File Name').replace('2022-01-03','20220103').splitlines()
        info=custody.describe(self.src.name,'\n'.join(lines+[lines[-1]]).encode())
        self.assertEqual((info['rows'],info['duplicates']),(1,1))
        with self.assertRaises(ValueError):
            custody.describe(self.src.name,'\n'.join(lines+[lines[-1].replace('10-K','25')]).encode())

    def test_earlier_filing_quarantined(self):
        body=self.src.read_bytes().replace(b'2022-01-03',b'2021-12-31')
        info=custody.describe(self.src.name,body)
        self.assertEqual((info['late_quarantined'],info['forms']['10-K']),(1,0))
