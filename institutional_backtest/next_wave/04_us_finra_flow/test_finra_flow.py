import unittest
import numpy as np
import pandas as pd
from study import HEADER, parse, timely, simulate, NAMES, target, schedule, ic_stats

KEY = '20240701'
ROW = KEY+'|XLK|6|2|10|B,Q'


def fixture(*rows):
    return ('\r\n'.join([HEADER,*rows,str(len(rows))])+'\r\n').encode()


class FlowTests(unittest.TestCase):
    def test_exempt_already_included_and_exact_match(self):
        self.assertEqual(parse(fixture(ROW,ROW.replace('XLK','XLKA')), KEY), {'XLK':.6})

    def test_invalid(self):
        for raw in [fixture(ROW,ROW),fixture(ROW.replace('6|2','6|7')),
                    fixture(ROW.replace('10','0')),fixture(ROW)[:-3]+b'2',
                    fixture(ROW.replace(KEY,'20240702'))]:
            with self.assertRaises(ValueError):
                parse(raw,KEY)

    def test_publication(self):
        day = pd.Timestamp(KEY)
        self.assertTrue(timely('Mon, 01 Jul 2024 22:00:00 GMT', day))
        for stamp in [None,'invalid','Mon, 01 Jul 2024 22:00:01 GMT','Tue, 02 Jul 2024 14:00:00 GMT']:
            self.assertFalse(timely(stamp, day))
        self.assertTrue(timely('Tue, 02 Jan 2024 23:00:00 GMT',pd.Timestamp('20240102')))

    def test_next_session(self):
        cal = schedule()
        self.assertEqual(len(cal),85)
        self.assertEqual(cal[56],(pd.Timestamp('20230901'),pd.Timestamp('20230905')))
        self.assertTrue(all(t < e for t,e in cal))

    def test_cash_ties(self):
        self.assertEqual(target(None).sum(),0)
        w = target(pd.Series(1.,index=NAMES[::-1]))
        self.assertEqual(list(w[w>0].index),sorted(NAMES)[:3])

    def test_drift_costs(self):
        p = pd.DataFrame(1.,index=range(3),columns=NAMES)
        p.loc[1:,NAMES[0]] = 2.
        w = np.zeros(9)
        w[:2] = .5
        weights = [(0,1,w),(1,2,w)]
        res = simulate(p,weights,0)
        self.assertAlmostEqual(res['net'],.5)
        self.assertAlmostEqual(res['turnover'],2+1/3)
        res = simulate(p,[(0,1,w),(1,2,w*0)],10)
        self.assertAlmostEqual(res['net'],1.5*.999/1.001-1)

    def test_missing_ic(self):
        self.assertEqual(ic_stats([np.nan]*6),{'n':0})
        self.assertEqual(ic_stats([1,-1,np.nan,1,-1,0])['mean'],0)


if __name__ == '__main__':
    unittest.main()
