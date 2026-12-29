"""Synthetic boundary cases plus pinned public-metadata replay, never synthetic P&L."""
import itertools
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
with patch.object(sys,'path',[str(ROOT),*sys.path]), patch.dict(sys.modules):
    for module in ['collect','event_clock','archive_check','audit','recheck']:
        sys.modules.pop(module,None)
    import collect as c
    import event_clock as e
    import archive_check as ar
    import recheck as r


def example():
    return ['0000000001-26-000001','8-K','2026-11-27','2026-11-27T17:00:00+00:00',['2.03']]


class Timing(unittest.TestCase):
    def test_no_proxy_fallback(self):
        with self.assertRaises(ValueError):
            e.align(example())
        with self.assertRaises(ValueError):
            e.align(example(),published='2026-11-27T17:03:00+00:00',received='2026-11-27T17:01:00+00:00')
        with self.assertRaises(ValueError):
            e.align(example(),proxy=True,received='2026-11-27T17:01:00+00:00')

    def test_early_close_delayed_receipt(self):
        row = example()
        self.assertEqual(e.DAYS[e.align(row,proxy=True)].isoformat(),'2026-11-27')
        strict = e.align(row,published=row[3],received='2026-11-27T17:00:01+00:00')
        self.assertEqual(e.DAYS[strict].isoformat(),'2026-11-30')

    def test_holiday_floor_and_dst(self):
        row = example()
        row[2:4] = ['2026-07-03','2026-07-02T12:00:00+00:00']
        self.assertEqual(str(e.DAYS[e.align(row,proxy=True)]),'2026-07-06')
        row[2:4] = ['2026-07-02','2026-07-02T19:00:01+00:00']
        self.assertEqual(str(e.DAYS[e.align(row,proxy=True)]),'2026-07-06')
        row[3]='2026-07-02T12:00:00'
        with self.assertRaises(ValueError):
            e.align(row,proxy=True)


class Screening(unittest.TestCase):
    def test_exact_tokens(self):
        row=example()
        self.assertTrue(e.qualifies(row))
        for tokens in [['12.03'],['2.03','2.02'],['1.03','2.03'],['2.04','2.03']]:
            self.assertFalse(e.qualifies(row[:4]+[tokens]))
        row[1]='8-K/A'
        self.assertFalse(e.qualifies(row))

    def test_dedup_and_conflict(self):
        row=example()
        f=dict(accessionNumber=[row[0]]*2,form=[row[1]]*2,filingDate=[row[2]]*2,
               acceptanceDateTime=['2026-11-27T17:00:00Z']*2,items=['2.03']*2)
        self.assertEqual(c.reduce_rows(f),([row],1))
        f['items'][1]='1.01'
        with self.assertRaises(ValueError):
            c.reduce_rows(f)
        f['items'][1]=''
        with self.assertRaises(ValueError):
            c.reduce_rows(f)

    def test_shared_accession(self):
        row=dict(identity=True,records=[example()])
        with self.assertRaises(ValueError):
            e.candidates({'A':row,'B':row},{'A':1,'B':2})

    def test_first_wins_and_minimum(self):
        i=e.BEGIN
        signals=[(i+offset,1,str(offset),'A',example()) for offset in [0,9,10]]
        peers={'A':{i},'B':set(),'C':set(),'D':set(),'E':{i+1}}
        matched,skipped,unmatched=e.match(signals,peers)
        self.assertEqual((len(matched),skipped,unmatched),(1,1,1))
        self.assertIn('E',matched[0][-1])

    def test_index_time(self):
        row=example()
        html=f'Form 8-K {row[0]} Filing Date {row[2]} Accepted 2026-11-27 12:00:00 Item 2.03'
        self.assertTrue(all(ar.verify(html.encode(),row).values()))
        self.assertFalse(ar.verify(html.replace('8-K','8-K/A').encode(),row)['form'])
        self.assertFalse(ar.verify(html.replace('12:00','11:00').encode(),row)['accepted_matches'])

    def test_censored_and_known(self):
        matched=[(20,'a','x',['b','c'])]
        any8={'b':{21},'c':set()}
        self.assertEqual(r.contamination(matched,any8,23)['count_bounds'],[1,2])
        self.assertEqual(r.contamination(matched,any8,30)['identified_count'],1)


class Review(unittest.TestCase):
    def test_length_by_exhaustive_enumeration(self):
        for h in (2,3,4):
            for dates in range(1,5):
                for groups in range(1,dates+1):
                    length = next(n for n in range(1,15) if any(
                        1+sum(y-x>=h for x,y in zip(idx,idx[1:]))>=groups
                        for idx in itertools.combinations(range(n),dates)))
                    self.assertEqual(length,r.planning(10,h,dates,groups)['minimum_sessions_for_joint_gates'])
        self.assertFalse(r.planning(210)['length_sufficient'])
        self.assertTrue(r.planning(211)['length_sufficient'])

    def test_no_future_membership(self):
        rows,_=r.frozen()
        signals,any8=e.candidates(rows,c.ISSUERS)
        for i,_,_,n,_ in signals:
            baseline=r.peer_prefix(rows,i,n)
            truncated={p:dict(records=[v for v in row['records'] if e.align(v,proxy=True)<=i])
                       for p,row in rows.items()}
            self.assertEqual(baseline,r.peer_prefix(truncated,i,n))
            self.assertEqual(baseline,sorted(p for p,s in any8.items() if p!=n and s.isdisjoint(range(i-10,i+1))))

    def test_integrity(self):
        with patch.dict(r.PINS,{'sec_facts.json':'0'*64}):
            with self.assertRaises(ValueError):
                r.frozen()

    def test_archived(self):
        result=r.recheck()
        self.assertEqual(result,json.loads((ROOT/'after.json').read_text()))
        self.assertEqual(result['proxy']['events'],json.loads((ROOT/'before.json').read_text())['proxy']['events'])
        self.assertEqual(result['strict_clock_blocks'],126)
        self.assertEqual(result['quality']['archive_index_matches'],3)
        self.assertIsNone(result['performance'])
        self.assertIsNone(result['proxy']['future_peer_disclosures']['identified_count'])
