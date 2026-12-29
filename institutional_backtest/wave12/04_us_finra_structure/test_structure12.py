"""Synthetic field and timestamp fixtures. No generated performance or orders."""
import csv
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture12 import HERE, sha
from calendar12 import schedule
from probe12 import probes
from registry12 import inspect_slot, SOURCE, plan, record_digest, window
from schema12 import CODE, MARKET, NAMES, load, validate


def row(day='2027-01-04'):
    item = ['']*129
    item[:5] = [MARKET,day.replace('-','')[2:],day,CODE,'CME']
    item[7] = '5000'
    item[101:105] = ['15.2','15.3','27.0','35.1']
    item[126] = CODE
    return item


def archive(rows,swap=False):
    sheet = io.StringIO()
    w = csv.writer(sheet)
    fields = [NAMES.get(i,str(i)) for i in range(129)]
    if swap:
        fields[101],fields[102] = fields[102],fields[101]
    w.writerow(fields)
    w.writerows(rows)
    out = io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        z.writestr('annual.txt',sheet.getvalue())
    return out.getvalue()


def fixture(body=None):
    if body is None:
        body = archive([row()])
    meta = dict(asof='2027-01-04',published='2027-01-06T20:31:00+00:00',
                received='2027-01-06T20:33:00+00:00',anchored='2027-01-06T20:35:00+00:00',
                vintage='original',code=CODE,url=SOURCE,sha256=sha(body),session_digest='a'*64,
                rights_digest='b'*64,release_digest='c'*64)
    # A self-pin is only a fixture for testing the comparison.
    return meta,body,{1:record_digest(schedule()[0],meta)}


class TestStructure12(unittest.TestCase):
    def test_repair(self):
        self.assertEqual(probes(),{'valid_clock':True,'false_accepts':[]})
        self.assertEqual(probes(),json.loads((HERE/'after.json').read_text()))

    def test_calendar(self):
        calendar = schedule()
        self.assertEqual(plan(),json.loads((HERE/'prospective_plan.json').read_text()))
        self.assertEqual(len({s['scheduled'] for s in calendar}),52)
        self.assertEqual(calendar[26]['split'],'embargo')
        self.assertEqual(calendar[46]['earliest'],'2027-11-26T09:30:00-05:00')
        for first,second in zip(calendar,calendar[1:]):
            self.assertEqual(first['exit'],second['earliest'])
        self.assertEqual(plan()['holiday_monday_slots'],[3,7,22,27,36])

    def test_all_boundaries(self):
        for slot in schedule():
            t = datetime.fromisoformat(slot['scheduled']).astimezone(timezone.utc)
            for micros,expected in [(-1,False),(0,True),(1,True),(1799999999,True),
                                    (1800000000,True),(1800000001,False)]:
                iso = (t+timedelta(microseconds=micros)).isoformat()
                meta = dict(asof=slot['asof'],published=iso,received=iso,anchored=iso,vintage='original')
                self.assertEqual(window(slot,meta),expected)

    def test_dst(self):
        self.assertTrue(schedule()[9]['close'].endswith('-05:00'))
        self.assertTrue(schedule()[10]['close'].endswith('-04:00'))
        self.assertTrue(schedule()[43]['close'].endswith('-04:00'))
        self.assertTrue(schedule()[44]['close'].endswith('-05:00'))

    def test_precision_and_naive(self):
        m,b,p = fixture()
        for anchor in ['2027-01-06T21:00:00.0000001+00:00','2027-01-06T20:35:00',None]:
            self.assertFalse(window(schedule()[0],dict(m,anchored=anchor)))

    def test_identity_and_concentration(self):
        self.assertEqual(str(validate(row())[1]),'-0.1')
        for index,bad in [(0,'other'),(1,'270105'),(3,'13874F'),(7,'0'),(101,'-1.0'),
                          (101,'NaN'),(102,'42.0'),(103,'101.0'),(126,'13874F')]:
            sample = row()
            sample[index]=bad
            with self.assertRaises(ValueError):
                validate(sample)

    def test_duplicates_and_schema_drift(self):
        for b in [archive([row(),row()]),archive([],False),archive([row()],True)]:
            with self.assertRaises(ValueError):
                load(b)

    def test_independent_digest(self):
        m,b,p = fixture()
        self.assertEqual(inspect_slot(1,[(m,b)],p),'metadata_only')
        self.assertEqual(inspect_slot(1,[(m,b)],{}),'no_independent_pin')
        self.assertEqual(inspect_slot(1,[(dict(m,rights_digest='f'*64),b)],p),'no_independent_pin')
        self.assertEqual(inspect_slot(1,[(m,b+b'x')],p),'digest_mismatch')

    def test_new_version(self):
        m,b,p = fixture()
        alt = dict(m,release_digest='d'*64)
        for a in [[(m,b),(alt,b)],[(alt,b),(m,b)]]:
            self.assertEqual(inspect_slot(1,a,p),'version_conflict')
        revision = dict(m,vintage='revision')
        self.assertEqual(inspect_slot(1,[(m,b),(revision,b)],p),'quarantine')
        revision['received']='2027-01-06T21:01:00+00:00'
        self.assertEqual(inspect_slot(1,[(revision,b),(m,b)],p),'metadata_only')

    def test_stale_or_future(self):
        for rows in [[row('2027-01-03')],[row(),row('2027-01-06')]]:
            m,b,p = fixture(archive(rows))
            self.assertEqual(inspect_slot(1,[(m,b)],p),'asof_mismatch')

    def test_broken_zip(self):
        m,b,p = fixture(b'not an archive')
        self.assertEqual(inspect_slot(1,[(m,b)],p),'invalid_archive')

    def test_whole_denominator(self):
        from registry12 import review_batch
        m,b,p = fixture()
        first = review_batch({1:[(m,b)]},p)
        self.assertEqual(first['status'],'data_blocked')
        self.assertEqual(first['verified'],1)
        self.assertEqual(first['checks'].count('no_timely_receipt'),51)
        with self.assertRaises(ValueError):
            review_batch({53:[]},{})

    def test_all_metadata_cannot_release(self):
        from registry12 import review_batch
        batches,pins,history = {},{},[]
        for slot in schedule():
            number = slot['slot']
            history.append(row(slot['asof']))
            body = archive(history)
            t = datetime.fromisoformat(slot['scheduled']).astimezone(timezone.utc).isoformat()
            m = dict(fixture(body)[0],asof=slot['asof'],published=t,received=t,anchored=t)
            pins[number] = record_digest(slot,m)
            batches[number] = [(m,body)]
        check = review_batch(batches,pins)
        self.assertEqual(check['verified'],52)
        self.assertEqual(check['status'],'metadata_only')
        self.assertFalse(check['execution_verified'])
        self.assertIsNone(check['performance'])

    def test_public_cadence(self):
        from cadence12 import compare
        result = compare()
        self.assertEqual(result,json.loads((HERE/'cadence_audit.json').read_text()))
        self.assertEqual((result['old_rule_matches'],result['calendar_matches'],
                          result['actual_times_verified']),(2,5,0))

    def test_restatement_preserves_original(self):
        from registry12 import review_batch
        first,b,pins = fixture()
        revised = row()
        revised[101:103] = ['15.3','15.4']  # Same spread hides a real revision
        for prior,reason in [([revised],'changed'),([], 'missing')]:
            later = archive(prior+[row('2027-01-11')])
            second = dict(first,asof='2027-01-11',sha256=sha(later))
            for key in ('published','received','anchored'):
                second[key] = second[key].replace('01-06','01-13')
            pins[2] = record_digest(schedule()[1],second)
            check = review_batch({1:[(first,b)],2:[(second,later)]},pins)
            self.assertEqual(check['checks'][:2],['metadata_only']*2)
            self.assertEqual(check['archive_conflicts'],[
                dict(detected_in_slot=2,prior_asof='2027-01-04',reason=reason)])
