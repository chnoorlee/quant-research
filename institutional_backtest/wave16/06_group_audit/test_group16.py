import json
import unittest
import audit16 as a
import pointer16 as p


class TestAudit(unittest.TestCase):
    def test_replay(self):
        result = a.audit()
        self.assertEqual(json.dumps(result,indent=2,sort_keys=True)+'\n',
                         (a.HERE/'evidence.json').read_text())
        self.assertEqual(result['prior_machine_overlap_months'],120)
        self.assertFalse(result['real_read_allowed'])
        self.assertEqual(result['bibliography']['missing'],67)
        self.assertIsNone(result['bibliography']['actual_components'])

    def test_pointer(self):
        raw = b'version https://git-lfs.github.com/spec/v1\noid sha256:'+b'a'*64+b'\nsize 123\n'
        self.assertEqual(p.parse_pointer(raw)['size'],123)
        for bad in (raw+b'!',b'PAR1',raw[:-1],raw.replace(b'sha256',b'other')):
            with self.assertRaises(ValueError):
                p.parse_pointer(bad)

    def test_tamper(self):
        with self.assertRaises(ValueError):
            a.pinned(a.HERE/'lock.json','0'*64)
        lock = json.loads((a.HERE/'lock.json').read_bytes())
        rec = json.loads((a.HERE/'receipts.json').read_bytes())
        prior = json.loads((a.ROOT/'wave13/06_public_data_viability/aggregate_check.json').read_bytes())
        prior['sha256_read']='f'*64
        with self.assertRaises(ValueError):
            a.exposure(lock,rec,prior)

    def test_transitive_bridge(self):
        rows = [('a','p','s','1'),('b','q','t','2'),('c','p','t','3'),('d','s','p','4')]
        self.assertEqual(a.graph(reversed(rows)),[('a','b','c'),('d',)])
        for last in [('z','r','','6'),('z','r','o','1'),('a','x','y','5')]:
            with self.assertRaises(ValueError):
                a.graph(rows+[last])

    def test_completions(self):
        # Same paper identities, different latent mechanisms.
        rows = list(zip('abcdef','112345','xyyuvw','ABCDEF'))
        self.assertEqual(a.distance(a.weights(a.graph(rows))),a.F(1,4))
        merged = [(k,p,'m',i) for k,p,_,i in rows]
        for g in (a.graph(merged),['a','b','c','d'],['ab','c','d'],['ab','b','c','d']):
            with self.assertRaises(ValueError):
                a.weights(g)

    def test_synthetic(self):
        r = a.synthetic()
        self.assertEqual((r['separate_cost_bp'],r['crossed_cost_bp']),(20,0))
        self.assertEqual(r['risks']['cancel']['status'],'BLOCKED_ZERO_VARIANCE')
        for k,v in zip(('aligned','partial','concentrate'),('1','9/100','25/16')):
            self.assertEqual(r['risks'][k]['ratio'],v)
            self.assertAlmostEqual(r['risks'][k]['correlation'],1)

    def test_scale_calendar(self):
        x = [-1,1]*60
        self.assertAlmostEqual(a.risk(a.MONTHS,x,x,'percent')['group_sd'],.01*(120/119)**.5)
        for m,y,u in [(a.MONTHS,x,'decimal'), (a.MONTHS,x[:-1],'percent'),
                      (a.MONTHS,x[:-1]+[None],'percent'),(a.MONTHS,[0]*120,'percent'),
                      (a.MONTHS[::-1],x,'percent'),([1]*120,x,'percent')]:
            with self.assertRaises(ValueError):
                a.risk(m,x,y,u)
