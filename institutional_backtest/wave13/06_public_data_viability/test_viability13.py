"""Real Treasury checks plus synthetic negative controls."""
from copy import deepcopy
import json
import unittest
import viability13 as v


class Checks(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(v.pinned(v.HERE/'auctions.json'))

    def test_real(self):
        self.assertEqual(len(v.bills(self.data)),4)
        with self.assertRaises(ValueError):
            v.bills(json.loads(v.pinned(v.HERE/'first_probe.json')))

    def test_bad_cashflows(self):
        for change in [dict(price='98.674191'),dict(maturity='2024-04-05'),
                       dict(discount_pct='0.05245'),dict(auction='2024-01-01'),
                       dict(security=self.data[1]['facts']['security'])]:
            bad=deepcopy(self.data)
            bad[0]['facts'].update(change)
            with self.assertRaises(ValueError):
                v.bills(bad)
        with self.assertRaises(ValueError):
            v.bills(self.data[:-1])

    def test_open_label_only(self):
        self.assertEqual(v.level(dict(scope='stock',rights='open')),'blocked')

    def test_no_repeated_window(self):
        prior=dict(ids=['prior'],signals=['earlier'],last_exit='2030-05-01T00:00:00Z')
        lock=dict(id='fresh',signal='new',frozen='2030-01-01T00:00:00Z',
                  first_observation='2030-02-01T00:00:00Z',last_exit='2030-03-01T00:00:00Z',
                  review='2030-04-01T00:00:00Z')
        with self.assertRaisesRegex(ValueError,'sequence'):
            v.forward(lock,prior)

    def test_lock_binding(self):
        prior=dict(ids=['prior'],signals=['old'],floor=59,last_exit='2029-12-31T00:00:00Z')
        proofs={k:v.hashlib.sha256(k.encode()).hexdigest() for k in v.CONTRACT_FIELDS}
        lock=dict(id='fresh',signal='new',frozen='2030-01-01T00:00:00Z',
                  first_observation='2030-02-01T00:00:00Z',last_exit='2030-03-01T00:00:00Z',
                  review='2030-04-01T00:00:00Z',batch_attempts=2,proofs=proofs,
                  prior_pin=v.hashlib.sha256(json.dumps(prior,sort_keys=True,separators=(',',':')).encode()).hexdigest())
        self.assertEqual(v.forward(lock,prior)['denominator'],64)
        self.assertTrue(v.forward(dict(lock,batch_attempts=6),prior)['halt'])
        for patch in [dict(review=lock['last_exit']),dict(prior_pin='0'*64),dict(proofs={}),
                      dict(signal='OLD'),dict(id='Prior'),dict(batch_attempts=True),dict(p=.001)]:
            with self.assertRaises(ValueError):
                v.forward(dict(lock,**patch),prior)

    def test_all_stock_evidence(self):
        proofs={k:v.hashlib.sha256(k.encode()).hexdigest() for k in v.STOCK_FIELDS}
        row=dict(scope='stock',rights='open',proofs=proofs)
        self.assertEqual(v.level(row),'execution_review')
        for k in proofs:
            bad=deepcopy(row)
            del bad['proofs'][k]
            self.assertEqual(v.level(bad),'blocked')
        self.assertFalse(v.audit()['stock_admission'])

    def test_replay(self):
        self.assertEqual(v.audit(),json.loads((v.HERE/'evidence.json').read_bytes()))

    def test_parse_synthetic(self):
        from treasury_probe import parse
        text="""January 02, 2024
TREASURY AUCTION RESULTS
Term and Type of Security 91-Day Bill
CUSIP Number 912AAAAAA
High Rate 1 5.000%
Price 98.736111
Issue Date January 04, 2024
Maturity Date April 04, 2024
"""
        self.assertEqual(parse(text)['price'],'98.736111')
        for bad in [text+'Price 98.736111\n',text.replace('91-Day','182-Day')]:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_panel_synthetic(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest('optional Parquet probe unavailable')
        from aggregate_probe import inspect_panel
        dates=[v.date(2000+i//12,i%12+1,1) for i in range(120)]
        def run(d,x):
            out=pa.BufferOutputStream()
            pq.write_table(pa.table(dict(date=d,a=x,b=[0.1]*120)),out)
            return inspect_panel(out.getvalue().to_pybytes())['status']
        self.assertEqual(run(dates,[1.0]*120),'metadata_only')
        self.assertEqual(run(dates,[float('nan')]*120),'quality_block')
        self.assertEqual(run(dates[:-1]+[dates[0]],[0.0]*120),'quality_block')
