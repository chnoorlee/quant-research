"""Offline public summaries and synthetic clock/receipt controls only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent))
import observe13 as o


class TestCFTC13(unittest.TestCase):
    def setUp(self):
        self.info=json.loads((o.ROOT/'initial.json').read_text())
        self.slot=o.checks()[0]
        self.t=datetime.fromisoformat(self.slot['utc'])

    def test_snapshot(self):
        self.assertEqual(self.info['schedule']['wednesdays'],52)
        self.assertEqual(self.info['schedule']['total'],104)
        self.assertFalse(self.info['index']['listed_2027'])
        self.assertEqual(o.checks(),json.loads((o.ROOT/'check_times.json').read_text()))
        self.assertEqual(self.slot['beijing'],'2027-01-07T04:35:00+08:00')
        self.assertIn('03:35',o.checks()[10]['beijing'])

    def test_window(self):
        for minute,result in [(-1,'silent_wait'),(0,'open'),(24,'open'),(25,'missed_window')]:
            self.assertEqual(o.window(self.slot,self.t+timedelta(minutes=minute)),result)

    def test_url_control(self):
        real=b'<a href="/files/dea/history/deacot2027.zip">official</a>'
        self.assertTrue(o.index_info(real)['listed_2027'])
        self.assertFalse(o.index_info(real+real)['listed_2027'])
        self.assertFalse(o.index_info(real.replace(b'/files',b'https://example.org/files'))['listed_2027'])

    def test_schedule_tamper(self):
        self.info['index']['listed_2027']=True
        self.info['schedule']['dates_digest']='changed'
        with self.assertRaisesRegex(ValueError,'review_schedule'):
            o.guard(self.info,self.slot)

    def test_time_guards(self):
        self.info['index']['listed_2027']=True
        for r in self.info['receipts']:
            r['start']=r['received']=self.slot['utc']
        o.guard(self.info,self.slot)
        self.info['receipts'][-1]['received']=(self.t+timedelta(minutes=26)).isoformat()
        with self.assertRaisesRegex(ValueError,'receipt_time'):
            o.guard(self.info,self.slot)

    def test_exclusive_deadline(self):
        self.info['index']['listed_2027']=True
        for r in self.info['receipts']:
            r['start']=r['received']=self.slot['utc']
        self.info['receipts'][-1]['received']=self.slot['close_utc']
        with self.assertRaisesRegex(ValueError, 'receipt_time'):
            o.guard(self.info,self.slot)

    def test_changed_and_missing(self):
        a=dict(slot=1,row_hashes={'first':'old','second':'x'})
        b=dict(slot=2,row_hashes={'first':'new'})
        self.assertEqual(o.compare(a,b),['first','second'])

    def test_no_network_early(self):
        with patch.object(o,'now',return_value=self.t-timedelta(seconds=1)),patch.object(o,'request') as req:
            self.assertEqual(o.observe(1),'silent_wait')
            req.assert_not_called()

    def test_failure_is_retained(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o,'LOCAL',Path(tmp)), \
             patch.object(o,'now',return_value=self.t),patch.object(o,'request',side_effect=ValueError('fetch_schedule_403')) as req:
            self.assertEqual(o.observe(1),'blocked_fetch_schedule_403')
            self.assertEqual(o.observe(1),'blocked_previous_attempt')
            self.assertTrue((Path(tmp)/'1/failure.json').exists())
            req.assert_called_once()

    def test_missing_prior_stops(self):
        t=datetime.fromisoformat(o.checks()[1]['utc'])
        with tempfile.TemporaryDirectory() as tmp, patch.object(o,'LOCAL',Path(tmp)), \
             patch.object(o,'now',return_value=t),patch.object(o,'request') as req:
            self.assertEqual(o.observe(2),'blocked_incomplete_slot_1')
            req.assert_not_called()

    def test_tamper_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            o.save(folder/'schedule.json',self.info['receipts'][0])
            (folder/'schedule.bin').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'receipt_schedule'):
                o.read(folder,'schedule')

    def test_mock_full_attempt_and_replay(self):
        from datetime import date
        def fake(folder,kind):
            body=kind.encode()
            (folder/(kind+'.bin')).write_bytes(body)
            o.save(folder/(kind+'.json'),dict(kind=kind,url=o.URLS[kind],size=len(body),
                sha256=o.sha(body),http='200',rc=0,start=self.slot['utc'],received=self.slot['utc']))
        with tempfile.TemporaryDirectory() as tmp,patch.object(o,'LOCAL',Path(tmp)), \
             patch.object(o,'now',return_value=self.t),patch.object(o,'request',side_effect=fake) as req, \
             patch.object(o,'index_info',return_value={'listed_2027':True}), \
             patch.object(o,'schedule_info',return_value=self.info['schedule']), \
             patch.object(o,'load',return_value={date(2027,1,4):(None,'mock')}):
            self.assertEqual(o.observe(1),'local_only')
            self.assertEqual(o.observe(1),'already_attempted')
            self.assertEqual(req.call_count,3)
            self.assertFalse(o.review(1)['independent_witness'])
            (Path(tmp)/'1/annual.bin').write_bytes(b'other!')
            with self.assertRaisesRegex(ValueError,'receipt_annual'):
                o.review(1)
