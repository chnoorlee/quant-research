"""Actual ledger replay, documentary schedules and isolated synthetic counterexamples."""
from copy import deepcopy
from fractions import Fraction
import json
import unittest
import audit12 as a
import freeze12 as f


class Audit(unittest.TestCase):
    def test_real(self):
        d = a.report()
        self.assertEqual(d,json.loads((a.HERE/'evidence.json').read_bytes()))
        self.assertEqual((d['batch']['registered'],d['batch']['denominator']),(58,59))
        self.assertEqual(d['batch']['status'],'HALT')
        self.assertEqual(len(set(d['prior_ids'])),50)
        self.assertEqual(d['calendars']['cftc_tentative_wednesday_slots'],52)
        self.assertEqual(d['calendars']['eia_2026_exception_minutes'],[1530]*6)

    def test_corrections(self):
        p = {'a':.001,'b':.02,'c':None,'d':.02}
        adj = a.adjust(list(p),p,59)
        self.assertEqual(adj['a'],dict(bh='1/250',bonferroni='59/1000'))
        self.assertEqual(adj['b']['bh'],'2/75')
        self.assertEqual(adj['b'],adj['d'])
        self.assertIsNone(adj['c'])
        for bad in (-.01,1.1,True,float('nan'),float('inf')):
            with self.assertRaises(ValueError):
                a.adjust(['a'],{'a':bad},59)
        for ids,d in [(['a','a'],59),(['a','b'],59),(['a'],58)]:
            with self.assertRaises(ValueError):
                a.adjust(ids,{'a':.1},d)

    def test_intake_reconciliation(self):
        rows = json.loads((a.HERE/'intake.json').read_bytes())['roles']
        prior = a.history()
        rows['02_us_sec_ownership']['ids'].extend(['MOMENTUM_MONTHLY','extra'])
        b = a.budget(prior,rows)
        self.assertEqual(b['denominator'],60)
        self.assertEqual(b['duplicate'],['MOMENTUM_MONTHLY'])
        self.assertEqual(b['status'],'HALT')
        del rows['02_us_sec_ownership']
        with self.assertRaises(ValueError):
            a.budget(prior,rows)

    def test_spending(self):
        self.assertEqual(sum(a.prospective_cap(n) for n in range(51,1001)),
                         Fraction(1,20)*(Fraction(1,51)-Fraction(1,1001)))


def synthetic():
    rows=[]
    for i,split in enumerate(['development','purge','validation','purge','confirmation']):
        day = f'2030-01-{7+i:02d}'
        rows.append(dict(asset='US_A',open=day+'T14:30:00Z',close=day+'T21:00:00Z',
                         label_end=day+'T21:00:00Z',split=split))
    return dict(id='fresh',mechanism='foo',freeze='2030-01-01T00:00:00Z',sessions=rows,embargo=1,
                bindings={k:f.key(k) for k in f.BINDINGS})


def receipts(plan):
    return [dict(plan=f.key(plan),session=f.key(r),observed=r['close'],receipt=f.key(['sig',i]),
                 subject=f.key(['content',i])) for i,r in enumerate(plan['sessions'])]


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.base = f.genesis()
        self.plan = synthetic()
        self.lock = f.bind(self.base,f.key(self.base),self.plan)
        self.head = f.key(self.lock)
        self.records = receipts(self.plan)
        self.end = '2030-01-12T00:00:00Z'

    def test_seal(self):
        sealed = f.seal(self.lock,self.head,self.records,self.end,'review_only')
        self.assertEqual(sealed['verified_days'],0)
        with self.assertRaises(ValueError):
            f.seal(sealed,f.key(sealed),self.records,self.end,'review_only')
        with self.assertRaises(ValueError):
            f.seal(self.lock,self.head,self.records,self.plan['sessions'][-1]['close'],'review_only')

    def test_reuse(self):
        closed = f.seal(self.lock,self.head,[],'2030-01-02T00:00:00Z','blocked')
        fresh = deepcopy(self.plan)
        fresh.update(id='fresh2',mechanism='bar',freeze='2030-01-03T00:00:00Z')
        fresh['bindings']['formula']=f.key('different')
        fresh['sessions'][0]['asset']='us_a'
        fresh['sessions']=fresh['sessions'][:1]+[dict(r,asset='us_a') for r in fresh['sessions'][1:]]
        with self.assertRaisesRegex(ValueError,'prior sample'):
            f.bind(closed,f.key(closed),fresh)

    def test_relabel(self):
        closed = f.seal(self.lock,self.head,[],'2030-01-02T00:00:00Z','blocked')
        fresh = deepcopy(self.plan)
        fresh.update(id='fresh2',mechanism='bar',freeze='2030-01-03T00:00:00Z')
        fresh['bindings']['formula']=f.key('different')
        for row in fresh['sessions']:
            row['open']=row['open'].replace('14:30','14:31')
        with self.assertRaisesRegex(ValueError,'prior sample'):
            f.bind(closed,f.key(closed),fresh)

    def test_bad_binding(self):
        for bad in [{'id':'MOMENTUM_MONTHLY'},{'freeze':self.end},{'embargo':0},{'bindings':{}}]:
            with self.assertRaises(ValueError):
                f.bind(self.base,f.key(self.base),dict(self.plan,**bad))
        self.plan['sessions'][0]['label_end']=self.plan['sessions'][1]['close']
        with self.assertRaises(ValueError):
            f.bind(self.base,f.key(self.base),self.plan)

    def test_replay(self):
        self.records[1]['subject']=self.records[0]['subject']
        with self.assertRaises(ValueError):
            f.seal(self.lock,self.head,self.records,self.end,'review_only')
        self.lock['locks'][0]['bindings']['costs']=f.key('cheaper')
        with self.assertRaises(ValueError):
            f.seal(self.lock,self.head,[],self.end,'blocked')

    def test_no_refunds(self):
        closed = f.seal(self.lock,self.head,[],self.end,'blocked')
        fresh = deepcopy(self.plan)
        fresh.update(id='fresh2',mechanism='new')
        fresh['bindings']['formula']=f.key('other')
        with self.assertRaisesRegex(ValueError,'earlier lock open'):
            f.bind(self.lock,self.head,fresh)
        with self.assertRaisesRegex(ValueError,'backdated'):
            f.bind(closed,f.key(closed),fresh)
        fresh['freeze']='2030-01-13T00:00:00Z'
        for i,row in enumerate(fresh['sessions']):
            for k in ('open','close','label_end'):
                row[k]=f'2030-01-{14+i}'+row[k][10:]
        locked = f.bind(closed,f.key(closed),fresh)
        self.assertEqual(locked['floor'],61)
        self.assertEqual(locked['statuses'],['blocked','reserved'])
        self.assertEqual(locked['previous'],f.key(closed))
        fresh['bindings']['formula']=f.key('formula')
        with self.assertRaisesRegex(ValueError,'identical formula'):
            f.bind(closed,f.key(closed),fresh)

    def test_day_and_time(self):
        p=deepcopy(self.plan)
        p['sessions'][0]['open']='2030-01-04T14:30:00Z'
        with self.assertRaisesRegex(ValueError,'daytime'):
            f.bind(self.base,f.key(self.base),p)
        self.records[-1]['observed']=self.end
        with self.assertRaisesRegex(ValueError,'receipt time'):
            f.seal(self.lock,self.head,self.records,self.end,'review_only')

    def test_alias_and_empty(self):
        self.plan['bindings']['costs']=f.key('other')
        self.assertEqual(f.key(self.lock),self.head)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            f.seal(self.lock,self.head,[],self.end,'review_only')
