import unittest
from collections import Counter
from datetime import date
from decimal import Decimal
from ownership import fractions, net, relative, schedule, submissions


class Tests(unittest.TestCase):
    def test_filing_not_transaction(self):
        r = dict(ISSUERTRADINGSYMBOL='AAPL', ISSUERCIK='0000320193',
                 ACCESSION_NUMBER='x', DOCUMENT_TYPE='4', FILING_DATE='05-JAN-2024',
                 PERIOD_OF_REPORT='01-JAN-2024')
        actual = submissions([r, r, dict(r, DOCUMENT_TYPE='4/A', ACCESSION_NUMBER='y')],
                             ['AAPL'], Counter())
        self.assertEqual(actual, {'x': ('AAPL', date(2024, 1, 5))})
        with self.assertRaises(ValueError):
            submissions([dict(r, ISSUERCIK='999')], ['AAPL'], Counter())

    def test_sales(self):
        r = dict(ACCESSION_NUMBER='x', TRANS_CODE='S', DIRECT_INDIRECT_OWNERSHIP='D',
                 SECURITY_TITLE='Common Stock', TRANS_ACQUIRED_DISP_CD='D', TRANS_DATE='d',
                 TRANS_SHARES='2', TRANS_PRICEPERSHARE='8', SHRS_OWND_FOLWNG_TRANS='98',
                 NONDERIV_TRANS_SK='9')
        records = [dict(r, NONDERIV_TRANS_SK='10', TRANS_SHARES='3', SHRS_OWND_FOLWNG_TRANS='95'),
                   r, r, dict(r, DIRECT_INDIRECT_OWNERSHIP='I'), dict(r, TRANS_CODE='P'),
                   dict(r, TRANS_PRICEPERSHARE='NaN')]
        counts = Counter()
        actual = list(fractions(records, {'x': ('company', 2)}, counts))
        self.assertEqual(actual, [('company', 2, Decimal('0.05'), 'x')])
        self.assertEqual(counts['duplicate_rows'], 1)
        self.assertEqual(counts['invalid_rows'], 1)

    def test_delay_holiday_max_cooldown(self):
        days = [1, 4, 5] + list(range(6, 60))
        events = [('a', d, Decimal(x), str(d)) for d, x in
                  [(1, '.01'), (2, '.06'), (5, '.04'), (days[20], '.05')]]
        self.assertEqual(list(schedule(events, days, Counter())),
                         [('a', 2, 22, False, '2'), ('a', 22, 42, True, str(days[20]))])

    def test_market(self):
        p = {'a': [10, 12], 'b': [10, 8]}
        self.assertEqual(relative('a', 0, 1, p, p, p), (1.2, 1))
        for bad in [0, None, float('nan')]:
            self.assertIsNone(relative('a', 0, 1, p, p, dict(p, b=[bad, 1])))

    def test_cost(self):
        self.assertAlmostEqual(net(1, 10), -20/10010)
        self.assertAlmostEqual(net(1.1, 0), .1)


if __name__ == '__main__':
    unittest.main()
