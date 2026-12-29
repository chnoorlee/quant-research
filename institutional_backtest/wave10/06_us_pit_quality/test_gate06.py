import json
from pathlib import Path
import tempfile
import unittest
from gate06 import admit, append, encode, get, plan, put, replay, split
from audit06 import audit

HERE = Path(__file__).resolve().parent
D = [f'2024-04-{i:02}T20:00:00Z' for i in range(1,13)]
OPEN = '2024-04-02T13:30:00Z'
REFS = ('raw_price','actions','membership','delisting','independent_replay')


class Synthetic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.s = Path(tmp.name)
        self.r = dict(vendor='a',second_vendor='b',price_version='1',action_version='1',
                      license_id='research',effective=D[0],published=D[0],received=D[0],
                      session='2024-04-01',reconciled=True,state='active',exit=None,
                      exit_return=None,unadjusted=2,adjusted=1,factor=.5,volume=12)
        self.r.update({k:put(self.s,k.encode()) for k in REFS})
        self.rows = {'A':self.r,'B':dict(self.r,state='delisted',exit=D[0],exit_return=-.6)}
        self.p = plan(self.s,['A','B'],[[D[0],OPEN],[D[1],'2024-04-03T13:30:00Z']],
                      '2024-03-30T00:00:00Z',put(self.s,b'params'),0)

    def snapshot(self):
        return put(self.s,encode(dict(close=D[0],rows=self.rows)))

    def log(self, policy=None, sealed=D[0], weights=None):
        return append(self.s,policy or self.p,None,self.snapshot(),D[0],sealed,
                      {'A':.5} if weights is None else weights)

    def test_cost_rewrite(self):
        bad = dict(json.loads(get(self.s,self.p)), commission_bp=0)
        with self.assertRaises(ValueError):
            self.log(put(self.s,encode(bad)))

    def test_placeholder(self):
        self.r['independent_replay'] = self.r['raw_price']
        with self.assertRaises(ValueError):
            self.log()

    def test_omissions(self):
        for row in self.rows.values():
            for field in list(row):
                if row['state']=='delisted' and field in ('volume','unadjusted','adjusted','factor'):
                    continue
                value = row.pop(field)
                with self.subTest(field=field), self.assertRaises((KeyError,ValueError)):
                    self.log()
                row[field] = value
        del self.rows['B']
        with self.assertRaises(ValueError):
            self.log()

    def test_timing(self):
        with self.assertRaises(ValueError):
            admit(self.s,self.snapshot(),['A','B'],D[0],1)
        for bad in [dict(received=D[1]),dict(published='2024-03-31T20:00:00Z'),dict(session='2024-03-31'),dict(factor=2),
                    dict(volume=0),dict(exit=D[1]),dict(second_vendor=' A ')]:
            orig = self.r.copy()
            self.r.update(bad)
            with self.assertRaises(ValueError):
                self.log()
            self.r.update(orig)

    def test_chain(self):
        first = self.log()
        for row in self.rows.values():
            row['session']='2024-04-02'
            row['received']=row['published']=D[1]
        new = put(self.s,encode(dict(close=D[1],rows=self.rows)))
        forged = put(self.s,encode(dict(json.loads(get(self.s,first)),targets={'A':-1})))
        with self.assertRaises(ValueError):
            append(self.s,self.p,forged,new,D[1],D[1],{'A':0})
        last = append(self.s,self.p,first,new,D[1],D[1],{'A':0})
        self.assertEqual(replay(self.s,self.p,last,2)['verified_prospective_days'],0)
        with self.assertRaises(ValueError):
            replay(self.s,self.p,first,2)
        (self.s/first).write_bytes(b'altered')
        with self.assertRaises(ValueError):
            replay(self.s,self.p,last,2)

    def test_targets(self):
        for bad in [{},{'B':0},{'A':-1},{'A':1.1},{'A':True}]:
            with self.assertRaises(ValueError):
                self.log(weights=bad)
        with self.assertRaises(ValueError):
            self.log(sealed=OPEN)

    def test_split(self):
        ends = D[1:]+['2024-04-13T20:00:00Z']
        self.assertEqual(split(D,ends,4,8,1),
                         dict(development=[0,1],validation=[4,5],confirmation=[8,9,10]))
        with self.assertRaises(ValueError):
            split(D,ends,4,8,0)


class Actual(unittest.TestCase):
    def test_real(self):
        self.assertEqual(audit(),json.loads((HERE/'evidence.json').read_bytes()))

    def test_public_notice_is_incomplete(self):
        notice = json.loads((HERE/'sec_notice.json').read_bytes())
        self.assertEqual(notice['form'],'25-NSE')
        self.assertTrue(all(notice[f] is None for f in ('exit_return','received_utc',
                         'permanent_security_id','raw_snapshot_sha256')))

    def test_missing_tree(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            self.assertEqual(len(audit(Path(tmp))['errors']),8)
