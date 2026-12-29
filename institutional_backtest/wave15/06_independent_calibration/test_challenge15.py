import unittest
import numpy as np
from scipy import stats
import challenge15 as c


class Checks(unittest.TestCase):
    def test_reference(self):
        # Dense kernel, direct binomial enumeration, library t test and direct product.
        for n in (56,80,112,160):
            idx=np.arange(n)
            kernel=np.maximum(0,1-np.abs(idx[:,None]-idx[None,:])/7)
            x=np.random.default_rng(51+n).normal(size=(256,n))
            x[:60]+=np.linspace(0,.8,60)[:,None]
            out=c.decisions(x)
            for i,delta in enumerate(c.SHIFTS):
                y=x+delta
                u=y-y.mean(axis=1,keepdims=True)
                h=np.sqrt(np.sum((u@kernel)*u,axis=1))
                expected=np.array([
                    stats.norm.sf(y.sum(axis=1)/h)<c.ALPHA,
                    stats.ttest_1samp(y,0,axis=1,alternative='greater').pvalue<c.ALPHA,
                    stats.binom.sf((y>0).sum(axis=1)-1,n,.5)<c.ALPHA,
                    np.prod(np.exp(y*.5-y**2/8),axis=1)>1380])
                np.testing.assert_array_equal(out[i],expected)

    def test_rotation(self):
        bits=np.zeros((3,3,4,2),dtype=bool)
        bits[:,1]=True
        bits[1,0,2,0]=True
        result=c.combine(bits)
        self.assertEqual(np.argwhere(result).tolist(),[[2,1,0],[2,5,0]])

    def test_intervals(self):
        for n in c.SIZES:
            self.assertAlmostEqual(c.bounds(0,n)[1],1-c.TAIL**(1/n))
            self.assertEqual(c.bounds(n,n)[1],1.)
            for k in (1,10,n//2,n-1):
                a,b=c.bounds(k,n)
                self.assertAlmostEqual(stats.binom.sf(k-1,n,a),c.TAIL,places=11)
                self.assertAlmostEqual(stats.binom.cdf(k,n,b),c.TAIL,places=11)
        for k in (True,-1,100):
            with self.assertRaises(ValueError):
                c.bounds(k,99)

    def test_exact_sign(self):
        for n in (56,80,112,160):
            _,k=c.critical(n)
            self.assertLess(stats.binom.sf(k-1,n,.5),c.ALPHA)
            self.assertGreaterEqual(stats.binom.sf(k-2,n,.5),c.ALPHA)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            c.decisions(np.full((1,56),np.inf))
        with self.assertRaises(ArithmeticError):
            c.decisions(np.ones((2,56)))
        with self.assertRaises(ValueError):
            c.draw(c.stream(0,0,0),c.LENGTHS[0],'missing')

    def test_streams_and_lengths(self):
        seeds=set()
        for s in range(2):
            for idx,lens in enumerate(c.LENGTHS):
                for j,model in enumerate(c.MODELS):
                    seeds.add(c.stream(s,idx,j).bytes(32))
                    x=c.draw(c.stream(s,idx,j),lens,model,5)
                    self.assertEqual([v.shape for v in x],[(5,n) for n in lens])
        self.assertEqual(len(seeds),32)

    def test_rare_bound(self):
        for n in (56,80,112,160):
            x=np.linspace(.299,.301,n)[None,:]
            self.assertTrue(c.decisions(x)[0].all())
            self.assertGreater(.98**n,c.ALPHA)


class Audit(unittest.TestCase):
    def test_control_family(self):
        import audit15
        d=audit15.report()
        self.assertEqual(d['methods_meeting_every_bound'],[])
        self.assertEqual([s['covered'] for s in d['stages']],[18,18])
        for stage in d['stages']:
            self.assertEqual(sum(sum(v.values()) for v in stage['null_counts'].values()),448)
        self.assertAlmostEqual(d['analytical'][56]['iid_hac_size'],.0052556854,9)
        self.assertAlmostEqual(d['analytical'][80]['iid_hac_size'],.0034600926,9)

    def test_precision(self):
        import audit15
        d=audit15.report()
        n=d['zero_hits_min_paths']
        self.assertLess(c.bounds(0,n)[1],c.ALPHA)
        self.assertGreaterEqual(c.bounds(0,n-1)[1],c.ALPHA)
        m=d['positive_component_min_n_for_80pct']
        self.assertLess(c.ALPHA/.98**(m-1),.8)
        self.assertGreaterEqual(c.ALPHA/.98**m,.8)

    def test_integrity(self):
        import audit15
        raw=(c.HERE/'stage0.json').read_bytes()
        with self.assertRaises(ValueError):
            audit15.read_stage(raw+b' ',0)
        for edit in (lambda rows: rows.pop(),lambda rows: rows.append(rows[0]),
                     lambda rows: rows[0].update(status='below'),
                     lambda rows: rows[0].update(upper=0),
                     lambda rows: rows[0].update(n=1)):
            data=audit15.read_stage(raw,0)
            edit(data['cells'])
            with self.assertRaises(ValueError):
                audit15.validate(data,0)
