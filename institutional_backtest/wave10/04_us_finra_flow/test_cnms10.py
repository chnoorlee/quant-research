"""Synthetic adversarial fixtures except the pinned metadata check."""
import sys
import unittest
import json
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from cnms10 import SPEC, DATES, ROOT, verify, digest
from replay10 import inspect, select, report

WINDOW = DATES[1]
DAY = WINDOW[0]


def data(values='0.000003|0.000001|0.000005', names=SPEC['universe']):
    head = 'Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market'
    return ('\n'.join([head]+[f'{DAY}|{name}|{values}|B,Q' for name in names]+[str(len(names))])).encode()


def receipt(at='2026-10-02T20:00:00+00:00', key='a'):
    return dict(start='2026-10-01T21:01:00+00:00',received=at,day=DAY,http='200',curl=0,
                sha256=key,verified=True)


class TestCNMS10(unittest.TestCase):
    def test_fraction(self):
        self.assertEqual(verify(data(),DAY),sorted(SPEC['universe'])[:3])
        self.assertEqual(verify(data('1|1|2'),DAY),verify(data(),DAY))

    def test_rank(self):
        self.assertIn('XLY',verify(data().replace(b'XLY|0.000003',b'XLY|0.000004'),DAY))

    def test_invalid_volumes(self):
        for s in ['NaN|0|2','2|3|4','2|0|1','0|0|0','0.1234567|0|1','1e1|0|20']:
            with self.assertRaises(ValueError):
                verify(data(s),DAY)

    def test_missing_duplicate_date_trailer(self):
        names = SPEC['universe']
        for b in [data(names=names[:-1]),data(names=names+names[:1]),data()+b'0',
                  data().replace(DAY.encode(),b'20261002')]:
            with self.assertRaises(ValueError):
                verify(b,DAY)

    def test_integrity(self):
        r = dict(receipt(key=digest(data())),size=len(data()))
        self.assertTrue(inspect(r,data())['verified'])
        with self.assertRaises(ValueError):
            inspect(r,data()[:-1]+b'0')

    def test_revision(self):
        first = receipt('2026-10-01T22:00:00+00:00','b')
        late = receipt('2026-10-02T20:00:00.000001+00:00','c')
        self.assertEqual(select(WINDOW,[late]),'no_receipt')
        self.assertEqual(select(WINDOW,[late,receipt(),first]),'a')
        self.assertEqual(select(WINDOW,[first,dict(receipt(),verified=False)]),'invalid_latest')

    def test_conflict_clock(self):
        for rows in [[receipt(),receipt(key='b')],[receipt('2026-10-02T16:00:00')],
                     [receipt('2026-09-30T12:00:00+00:00')]]:
            with self.assertRaises(ValueError):
                select(WINDOW,rows)

    def test_pinned(self):
        e = json.loads((ROOT/'evidence.json').read_text())
        self.assertEqual(report(e['receipts']),e['audit'])
        self.assertEqual([r['local_only'] for r in e['audit']['days'][:4]],['no_receipt']*4)
        self.assertIsNone(e['audit']['performance'])
