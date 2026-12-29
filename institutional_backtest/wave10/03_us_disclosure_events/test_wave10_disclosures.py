"""Offline checks. Fabricated fixtures are used only for boundary tests."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
with patch.object(sys,'path',[str(ROOT),*sys.path]):
    import replicate as r
    import acquire as a

D = a.DAYS
ROWS = json.loads((ROOT/'extended.json').read_text())


class TestAudit(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(D[a.slot('2025-12-24T17:01Z','2025-12-24')].day,26)
        self.assertEqual(D[a.slot('2026-06-18T19:01Z','2026-06-18')].day,22)
        self.assertEqual(D[a.slot('2026-01-08T12:01Z','2026-01-09')].day,9)
        with self.assertRaises(ValueError):
            a.slot('2026-01-08','2026-01-08')

    def test_conflicts(self):
        f = dict(accessionNumber=['a','a','b','c'],form=['8-K','8-K','8-K/A','4'],
                 items=['2.02','2.02','2.02',''],acceptanceDateTime=['2026-01-05T12:00Z']*4,
                 filingDate=['2026-01-05','2026-01-05','2025-12-01','2026-07-20'])
        result = a.extract(f,False)
        self.assertEqual((result['duplicates'],len(result['events'])),(1,1))
        f['items'][1] = '12.02'
        with self.assertRaises(ValueError):
            a.extract(f,False)

    def test_overlap(self):
        pairs,stats = r.build({'a':dict(events=[10,14,15],any8=[10,14,15]),
                               'b':dict(events=[],any8=[])},{'s':['a','b']},5,30)
        self.assertEqual(set(pairs),{10,15})
        self.assertEqual(stats['same_name_overlaps'],1)

    def test_gate_before_price(self):
        with patch.object(r,'market',side_effect=AssertionError):
            self.assertEqual(r.run(json.loads((ROOT/'metadata.json').read_text())),
                             json.loads((ROOT/'round_b.json').read_text()))
            damaged = dict(ROWS,JPM=dict(ROWS['JPM'],events=[]))
            self.assertEqual(r.run(damaged)['status'],'blocked')

    def test_real_prefix(self):
        for groups,lo,hi in [({'XLK':a.OLD_DATA['result']['covered']},'2023','2026'),
                             (a.GROUPS,'2026','2026-07')]:
            begin,end = D.searchsorted(lo),D.searchsorted(hi)
            pairs,_ = r.build(ROWS,groups,begin,end)
            for i,v in pairs.items():
                prefix = {n:{k:[x for x in row[k] if x<=i] for k in ('events','any8')}
                          for n,row in ROWS.items()}
                self.assertEqual(v,r.build(prefix,groups,begin,i+1)[0][i])
                for name,peers,sector in v:
                    expected = {p for p in groups[sector]
                                if not set(prefix[p]['any8']).intersection(range(i-5,i+1))}
                    self.assertEqual(set(peers),expected)
                    self.assertNotIn(name,peers)

    def test_replay(self):
        actual = r.run(ROWS)
        expected = json.loads((ROOT/'round_c.json').read_text())
        for k in ('prior','coverage','market','status'):
            self.assertEqual(actual[k],expected[k])
        for b in actual['net_bp']:
            self.assertAlmostEqual(actual['net_bp'][b],expected['net_bp'][b])
        self.assertAlmostEqual(actual['hac']['p'],expected['hac']['p'])

    def test_bad_fill(self):
        op,vol = r.market({})
        i = ROWS['JPM']['events'][0]
        vol.loc[D[i+6],'JPM']=0
        with self.assertRaises(ValueError):
            r.returns(op,vol,i,'JPM',['V'],'XLF')
