"""Synthetic failure fixtures and checks of published aggregate evidence."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bls_watch as w

CAL = '<td>December 2026</td><td>Jan. 13, 2027</td><td>08:30 AM</td>'


class TestWatch(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(w.schedule(CAL,'check')['2026-12'],'2027-01-13T08:30:00-05:00')
        for bad in (CAL*2,CAL.replace('13','14'),CAL.replace('08:30','09:00')):
            with self.assertRaises(ValueError):
                w.schedule(bad,'check')

    def test_utc_bounds(self):
        for minute,ok in [(30,False),(31,True),(35,True),(36,False)]:
            self.assertEqual(w.within('first',datetime(2027,1,13,13,minute,tzinfo=timezone.utc)),ok)

    def test_budget(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(w,'DATA',Path(tmp)), patch.object(w.subprocess,'run') as run:
            for k in ('calendar','baseline'):
                with self.assertRaises(ValueError):
                    w.capture(k)
            with patch.object(w,'now',return_value=datetime(2027,1,13,13,31,tzinfo=timezone.utc)):
                with self.assertRaisesRegex(ValueError,'missing'):
                    w.capture('first')
            run.assert_not_called()

    def test_duplicate_and_drift(self):
        def fake(args,**kwargs):
            Path(args[args.index('-o')+1]).write_text(CAL)
            return w.subprocess.CompletedProcess(args,0,b'200')
        with tempfile.TemporaryDirectory() as tmp, patch.object(w,'DATA',Path(tmp)), patch.object(w,'guard'), patch.object(
                w,'now',return_value=datetime(2027,1,12,14,10,tzinfo=timezone.utc)), patch.object(w.subprocess,'run',side_effect=fake) as run:
            w.capture('check')
            self.assertEqual(w.inspect('check')['status'],'OBSERVED')
            with self.assertRaises(FileExistsError):
                w.capture('check')
            self.assertEqual(run.call_count,1)
            (Path(tmp)/'check/body').write_text('drift')
            self.assertEqual(w.inspect('check')['status'],'INVALID_RECEIPT')

    def test_no_promotion(self):
        slots={s:dict(status='NO_RECORD') for s in w.SLOTS}
        slots['second']=dict(status='OBSERVED',sha256='b',facts=dict(change_tenths=2))
        self.assertEqual(w.compare(slots)['status'],'NO_FIRST_SLOT')
        slots['first']=dict(status='OBSERVED',sha256='a',facts=dict(change_tenths=1))
        slots['revision']=dict(status='OBSERVED',sha256='c',facts=dict(change_tenths=5,prior_tenths=0))
        pairs=w.compare(slots)['pairs']
        self.assertFalse(pairs['second']['threshold_flip'])
        self.assertTrue(pairs['revision']['threshold_flip'])

    def test_baseline(self):
        report=json.loads((HERE/'baseline.json').read_text())
        self.assertEqual(report['slots']['baseline']['facts']['change_tenths'],-46)
        self.assertFalse(report['performance_allowed'])
        self.assertFalse(report['independent_witness'])
        self.assertEqual(report['comparison']['status'],'NO_FIRST_SLOT')

    def test_conflict(self):
        with patch.object(w,'extract',return_value=dict(change_tenths=-46,prose_values=[-46])):
            with self.assertRaisesRegex(ValueError,'conflicting'):
                w.issue('2026-12','The energy index rose 4.6 percent over the month.')

    def test_schedule_handoff(self):
        jobs=json.loads((HERE/'schedule.json').read_text())['jobs']
        self.assertEqual(len(jobs),7)
        for job in jobs:
            slot=job['command'].split()[-1]
            self.assertTrue(w.within(slot,datetime.fromisoformat(job['recommended'])))
            self.assertFalse(w.within(slot,datetime.fromisoformat(job['end_exclusive'])))

    def test_failure_barrier(self):
        frozen=json.loads((HERE/'baseline.json').read_text())['slots']
        for status in ('DENIED','INTERRUPTED','INVALID_RECEIPT'):
            records=dict(frozen,check={'status':'OBSERVED'},first={'status':status})
            with patch.object(w,'inspect',side_effect=records.get):
                with self.assertRaisesRegex(ValueError,'stop after'):
                    w.guard('second')

    def test_calendar_lock(self):
        frozen=json.loads((HERE/'baseline.json').read_text())['slots']
        with patch.object(w,'inspect',side_effect=frozen.get):
            with self.assertRaisesRegex(ValueError,'prior-day'):
                w.guard('first')
