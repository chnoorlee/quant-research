import copy
import json
import unittest
import pool14 as p
from metadata14 import pointer


def fixture(n=20):
    rows={}
    for i in range(n):
        rows[f'S{i:03}']=dict(doi=f'10.1234/p{i}',mechanism=f'm{i}',sign=1,
          original_direction=True,novel=True,prior_clear=True,original=True,
          sample_end='2004-02',first_public='2005-06-01',publication='2007-12-31',
          primary={k:dict(url='https://example.org/paper',locator='p1',sha256=p.digest(k)) for k in p.EVIDENCE})
    a=dict(reviewer='02',inventory=p.digest(sorted(rows)),file_sha=p.FILE_SHA,plan=p.PLAN,
           policy=p.POLICY,blinded=True,rows=rows)
    b=copy.deepcopy(a)
    b['reviewer']='03'
    return a,b


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.a,self.b=fixture()
        self.pin=self.a['inventory']

    def run_check(self):
        return p.compare(self.a,self.b,self.pin,20,set())

    def test_valid_never_releases(self):
        d=self.run_check()
        self.assertTrue(d['minimum_met'])
        self.assertFalse(d['return_access'])

    def test_author_sign_is_integer(self):
        self.b['rows']['S000']['sign']=True
        with self.assertRaises(ValueError):
            self.run_check()

    def test_bridge(self):
        for doc in (self.a,self.b):
            doc['rows']['S002'].update(doi='10.1234/p0',mechanism='m1')
        res=self.run_check()
        self.assertEqual(len(res['provisional']),18)
        self.assertEqual(res['excluded']['S001'],'duplicate:S000')

    def test_blind(self):
        for k in ('p_value','performance','coverage','selected'):
            self.a['rows']['S000'][k]=True
            with self.assertRaises(ValueError):
                self.run_check()
            del self.a['rows']['S000'][k]
        self.b['blinded']=False
        with self.assertRaises(ValueError):
            self.run_check()

    def test_dates_and_evidence(self):
        for key,bad in [('publication','2008-01-01'),('first_public','2007'),
                        ('sample_end','2007-13'),('primary',{}),('prior_clear',1)]:
            item=copy.deepcopy(self.a['rows']['S000'])
            item[key]=bad
            with self.assertRaises(ValueError):
                p.normalized(item)

    def test_census_tamper(self):
        self.b['rows']['S021']=self.b['rows'].pop('S000')
        with self.assertRaises(ValueError):
            self.run_check()

    def test_difference(self):
        self.b['rows']['S000']['sign']=-1
        self.b['rows']['S001']={'exclude':'unknown_dates'}
        res=self.run_check()
        self.assertFalse(res['minimum_met'])
        self.assertEqual(len(res['provisional']),18)

    def test_pointer(self):
        blob=('version https://git-lfs.github.com/spec/v1\noid sha256:'+p.FILE_SHA+'\nsize 1439671\n').encode()
        self.assertTrue(pointer(blob)['matches'])
        self.assertFalse(pointer(blob.replace(b'1439671',b'1439672'))['matches'])
        with self.assertRaises(ValueError):
            pointer(b'PAR1')

    def test_reviewer_binding(self):
        self.b['reviewer']='02'
        with self.assertRaises(ValueError):
            self.run_check()
        self.b['reviewer']='03'
        self.a['policy']='0'*64
        with self.assertRaises(ValueError):
            self.run_check()
        with self.assertRaises(ValueError):
            json.loads('{"a":true,"a":false}',object_pairs_hook=p.unique)

    def test_prior_hold(self):
        res=p.compare(self.a,self.b,self.pin,20,{'S002'})
        self.assertFalse(res['minimum_met'])
        self.assertNotIn('S002',res['provisional'])

    def test_linear_chain(self):
        rows={'a':{'doi':'z','mechanism':'q'}, 'A':{'doi':'j','mechanism':'w'},
              'B':{'doi':'z','mechanism':'w'},'b':{'doi':'j','mechanism':'a'},
              'c':{'doi':'k','mechanism':'e'}}
        self.assertEqual(p.components(rows),[['A','B','a','b'],['c']])
        self.assertEqual(p.components(dict(reversed(list(rows.items())))),p.components(rows))


class Replay(unittest.TestCase):
    def test_design(self):
        import audit14 as d
        self.assertEqual(d.audit(),json.loads((p.HERE/'evidence.json').read_bytes()))
        self.assertEqual([r['scored'] for r in d.design()['spans']],[80,56,56])
        self.assertTrue(d.design(2)['overflow'])
        self.assertEqual(d.design(2)['raw_p_strict'],'1/1400')
        with self.assertRaises(ValueError):
            d.design(False)

    def test_drift(self):
        import audit14 as d
        a,b=(json.loads((p.HERE/f).read_bytes()) for f in ('provenance.json','attribution.json'))
        for target,field in ((a['pointer'],'oid'),(b['pointer'],'commit'),(b['card'],'cc_by_4')):
            original=target[field]
            target[field]=None
            with self.assertRaises(ValueError):
                d.license_check(a,b)
            target[field]=original

    def test_statistic(self):
        import null14
        import numpy as np
        x=np.array([2.,0.,3.,1.,5.,4.,1.,0.,2.])
        u=x-x.mean()
        variance=sum(u[i]*u[j]*max(0,1-abs(i-j)/7) for i in range(9) for j in range(9))/81
        self.assertAlmostEqual(null14.statistic(x[None,:])[0],x.mean()/variance**.5)
        with self.assertRaises(ValueError):
            null14.statistic(np.ones((2,56)))

    def test_spans(self):
        from audit14 import spans
        a={f'{i}-{i}':p.digest(i) for i in range(5)}
        b={str((i,i+1)):p.digest(i) for i in range(5)}
        self.assertEqual(spans(a,b),5)
        b['(1, 2)']=p.digest(0)
        with self.assertRaises(ValueError):
            spans(a,b)
