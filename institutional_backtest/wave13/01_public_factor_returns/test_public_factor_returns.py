"""Offline tests. CSV contents below are entirely artificial."""
from pathlib import Path
import io
import json
import numpy as np
import sys
import unittest
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
try:
    from french import read_archive
    import research as model
finally:
    sys.path.pop(0)


def fake(lines):
    body=io.BytesIO()
    with zipfile.ZipFile(body,'w') as z:
        z.writestr('artificial.csv',',Mkt-RF,SMB,HML,RMW,CMA,RF\n'+'\n'.join(lines))
    return body.getvalue()


class Archive(unittest.TestCase):
    def setUp(self):
        self.rows=[f'1963{m:02d},1,2,3,4,5,6' for m in range(7,13)]
        self.rows+=[f'1964{m:02d},1,2,3,4,5,6' for m in range(1,8)]

    def test_units_and_annual(self):
        dates,x=read_archive(fake(self.rows+['','annual','1963,1,2,3,4,5,6']),1964)
        self.assertEqual(len(dates),13)
        np.testing.assert_allclose(x[0],np.arange(1,6)/100)

    def test_gap(self):
        with self.assertRaises(ValueError):
            read_archive(fake(self.rows[1:]),1964)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            read_archive(fake(self.rows+self.rows[-1:]),1964)

    def test_hidden_month(self):
        with self.assertRaises(ValueError):
            read_archive(fake(self.rows+['',self.rows[0]]),1964)

    def test_missing(self):
        for value in ['-99.99','-999','NaN','Inf','']:
            with self.assertRaises(ValueError):
                read_archive(fake([self.rows[0].replace(',2,',','+value+',')]+self.rows[1:]),1964)


class Mechanics(unittest.TestCase):
    def setUp(self):
        self.x=np.random.default_rng(1).normal(0,.02,size=(120,5))

    def test_future_and_skip(self):
        x=self.x[:,1:].copy()
        w=model.weights(x)
        x[36:]*=1000
        np.testing.assert_array_equal(w[0],model.weights(x)[0])
        self.assertFalse(np.allclose(w[1],model.weights(x)[1]))

    def test_known_ratio(self):
        x=np.arange(60)[:,None]*np.array([1,2,4,8])
        np.testing.assert_allclose(model.weights(x)[0],np.array([8,4,2,1])/15)

    def test_constant(self):
        with self.assertRaises(ValueError):
            model.weights(np.ones((50,4)))

    def test_roundtrip(self):
        x=np.zeros((39,4))
        r,t=model.overlay(x,np.array([[1,0,0,0],[0,1,0,0]]),10)
        np.testing.assert_allclose(t,[1,3])
        self.assertAlmostEqual(r.sum(),-.004-.02/12)

    def test_independent_hac(self):
        y,b,m=self.x[:,:3].T
        X=np.column_stack([np.ones(len(y)),b,m])
        beta=np.linalg.lstsq(X,y,rcond=None)[0]
        scores=X*(y-X@beta)[:,None]
        h=np.arange(len(y))
        K=np.maximum(1-abs(h[:,None]-h)/7,0)
        A=np.linalg.inv(X.T@X)
        V=A@scores.T@K@scores@A
        stat=model.hac(y,b,m)
        self.assertAlmostEqual(stat['t'],beta[0]/np.sqrt(V[0,0]),places=11)

    def test_bootstrap_pairing(self):
        y=self.x[:,0]
        self.assertEqual(model.bootstrap(y,y,23),[0.,0.])

    def test_evidence(self):
        result=json.loads((ROOT/'results.json').read_text())
        self.assertEqual(result['status'],'rejected')
        primary=result['primary']
        self.assertEqual([v['n'] for v in primary['segments'].values()],[323,143,155])
        self.assertEqual(primary['raw_p'],max(v['hac']['one_sided_p'] for v in primary['segments'].values()))
        self.assertTrue(all(v['vetoes'] for v in primary['segments'].values()))
