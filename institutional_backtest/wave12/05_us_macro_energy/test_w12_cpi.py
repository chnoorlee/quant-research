"""Synthetic unit cases. No synthetic economic evidence."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit_bls as a
import receipt_check as rc


class TestTiming(unittest.TestCase):
    def setUp(self):
        self.row = dict(month='2019-01',embargo_utc='2019-02-13T13:30:00+00:00',
                        change_tenths=12)
        self.first = dict(published='2019-02-13T13:30:00Z', received='2019-02-13T13:31:00Z',
                          sha256='a'*64,witness_sha256='a'*64,replaces=None,change_tenths=12)
        self.chain = dict(month='2019-01',source='agency',witness='independent',
                          decision='2019-02-14T21:00:00Z',versions=[self.first])

    def test_witness_aliases(self):
        for alias in ("agency ", "Agency", "ａｇｅｎｃｙ", "agency\u200b", "agency"):
            with self.subTest(alias=alias), self.assertRaises(ValueError):
                rc.check(self.row, dict(self.chain, witness=alias))

    def test_never_grants(self):
        self.assertEqual(rc.check(self.row,self.chain),'STRUCTURE_ONLY')

    def test_inverted_or_late(self):
        for v in ['2019-02-13T13:29:00Z','2019-02-14T21:00:00Z','2019-02-13T13:31:00']:
            with self.subTest(time=v), self.assertRaises(ValueError):
                rc.check(self.row,dict(self.chain,versions=[dict(self.first,received=v)]))

    def test_conflicts(self):
        for patch in [dict(change_tenths=13),dict(witness_sha256='b'*64),
                      dict(replaces='a'*64),dict(published='2019-02-13T13:00:00Z')]:
            with self.assertRaises(ValueError):
                rc.check(self.row,dict(self.chain,versions=[dict(self.first,**patch)]))

    def test_revision(self):
        second = dict(self.first,sha256='b'*64,witness_sha256='b'*64,replaces='a'*64,
                      published='2019-02-15T12:00:00Z',received='2019-02-15T12:01:00Z')
        self.chain['versions'].append(second)
        self.assertEqual(rc.check(self.row,self.chain),'STRUCTURE_ONLY')
        second['published']='2019-02-14T12:00:00Z'
        with self.assertRaises(ValueError):
            rc.check(self.row,self.chain)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):
            rc.preflight([], [self.chain,deepcopy(self.chain)])


class TestExtraction(unittest.TestCase):
    def test_embargo(self):
        header = 'embargoed until 8:30 a.m. (EDT) July 12, 2019'
        url = 'cpi_07122019.htm'
        self.assertEqual(a.clock(header,url).utcoffset().total_seconds(),-14400)
        with self.assertRaises(ValueError):
            a.clock(header.replace('EDT','EST'),url)
        with self.assertRaises(ValueError):
            a.clock(header,'cpi_07132019.htm')

    def test_rounding(self):
        self.assertEqual(a.tenths('-.1'),-1)
        self.assertEqual(a.tenths('.0'),0)
        for bad in ('nan','4','1.21',''):
            with self.assertRaises(ValueError):
                a.tenths(bad)

    def test_order_and_dependence(self):
        rows = [dict(month=k,change_tenths=int(i%18<9)) for i,k in enumerate(a.MONTHS)]
        self.assertFalse(a.sample(rows)['eligible'])
        self.assertLess(a.sample(rows)['effective'],48)
        self.assertFalse(a.sample(rows[::-1])['eligible'])
        self.assertFalse(a.sample(rows[:-1])['eligible'])


class TestArchive(unittest.TestCase):
    def test_two_formats(self):
        header = ('embargoed until 8:30 a.m. (EST) February 13, 2019\n'
                  'CONSUMER PRICE INDEX - JANUARY 2019\n'
                  'The energy index declined slightly in January falling 0.1 percent.\n'
                  'Table A. Seasonally adjusted changes from preceding month\n')
        def block(tag,values):
            line = ''.join(f'<span class="datavalue">{x}</span>' for x in values)
            return f'<th id="{tag}.r.1.2"><p class="sub1">Energy</p></th>{line}</tr>'
        values = ['.0']*6+['-.1','4.0']
        t1 = block('cpipress1',['.0']*8+['-.1'])
        for section in [' Energy.... '+' '.join(values)+'\n Energy commodities\n energy.... 4.0',
                        'cpi_pressa.h.1'+block('cpi_pressa',values)]:
            args = ('2019-01','cpi_02132019.htm')
            result = a.extract(*args,header+section+t1)
            self.assertTrue(result['prose_match'])
            self.assertEqual(result['change_tenths'],-1)
            with self.assertRaisesRegex(ValueError,'Table 1 disagreement'):
                a.extract(*args,header+section+t1.replace('-.1','2.0'))

    def test_committed_audit(self):
        report = json.loads((HERE/'audit.json').read_text())
        records = json.loads((HERE/'sources.json').read_text())
        rows = report['rows']
        self.assertEqual([r['month'] for r in rows],a.MONTHS)
        self.assertEqual(set(records),set(a.MONTHS)|{'index'})
        self.assertFalse(report['performance_allowed'])
        self.assertIsNone(report['returns'])
        self.assertEqual(rc.preflight(rows,[])['missing'],72)
        pairs = [(rows[i-j]['change_tenths'],row['history_tenths'][-j])
                 for i,row in enumerate(rows) for j in range(1,min(6,i)+1)]
        self.assertEqual(len(pairs),411)
        self.assertEqual(sum(x!=y for x,y in pairs),report['changed'])
        self.assertEqual(sum((x>0)!=(y>0) for x,y in pairs),report['flips'])
        self.assertEqual(rows[35]['change_tenths'],-4)
        self.assertEqual(rows[36]['prior_tenths'],9)
        self.assertAlmostEqual(a.sample(rows)['effective'],report['table_sign_sample']['effective'])

    def test_vintage_calendar(self):
        records = json.loads((HERE/'sources.json').read_text())
        rows = json.loads((HERE/'audit.json').read_text())['rows']
        self.assertEqual(len({records[r['month']]['sha256'] for r in rows}),72)
        for r in rows:
            day = a.datetime.fromisoformat(r['embargo_utc']).astimezone(a.EAST)
            self.assertTrue(records[r['month']]['url'].endswith(day.strftime('cpi_%m%d%Y.htm')))
            self.assertEqual((day.hour,day.minute),(8,30))
        self.assertTrue(rows[0]['reissue'])
        self.assertTrue(rows[63]['known_early_file_notice'])
