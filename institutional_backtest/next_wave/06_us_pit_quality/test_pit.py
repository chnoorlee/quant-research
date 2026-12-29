"""All counterexamples are synthetic. Only test_replay reads repository data."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

import exchange_calendars as xc
from pit import Event, asof, freeze, inclusion, next_open, verified
from audit import audit, HERE

T = datetime(2024, 7, 3, 17, tzinfo=timezone.utc)
D = timedelta(days=1)
Z = timedelta(0)


class Checks(unittest.TestCase):
    def test_availability(self):
        old = Event('A', T-D, T-D, T-D, 1)
        for later in (Event('A', T+D, T-D, T, 2), Event('A', T, T+D, T+D, 2),
                      Event('A', T, T, T+D, 2)):
            self.assertEqual(asof([later, old], T)['A'], old)
        new = Event('A', T, T, T, 2)
        self.assertEqual(asof([new, old], T, D)['A'], old)
        self.assertEqual(asof([new, old], T)['A'], new)

    def test_revision(self):
        first = Event('A', T-D, T-D, T-D, 1)
        revision = Event('A', T-D, T, T, 2)
        self.assertEqual(asof([first, revision], T-D)['A'], first)
        self.assertEqual(asof([revision, first], T)['A'], revision)
        with self.assertRaises(ValueError):
            asof([first, first], T)

    def test_invalid(self):
        for row in (Event('A', T, T, T, float('nan')), Event('A', T, T, T-D, 2),
                    Event('A', T, T, T.replace(tzinfo=None), 1)):
            with self.assertRaises(ValueError):
                asof([row], T)
        with self.assertRaises(ValueError):
            asof([], T, -D)

    def test_population(self):
        m = [Event(i, T-D, T-D, T-D, 1) for i in 'ABCD'] + [Event('B', T, T, T, 0)]
        f = [Event('A', T, T, T, 3), Event('C', T-2*D, T-D, T, 2)]
        self.assertEqual(inclusion('ABCDE', m, f, T, Z, D),
                         dict(A='included', B='excluded', C='stale', D='missing',
                              E='unknown_membership'))
        with self.assertRaises(ValueError):
            inclusion('AA', m, f, T, Z, D)

    def test_half_day_holiday(self):
        cal = xc.get_calendar('XNYS', start='2024-06-01', end='2024-08-01')
        target = datetime(2024, 7, 5, 13, 30, tzinfo=timezone.utc)
        self.assertEqual(next_open(cal, T, [target]), target)
        for opens in ([], [target, target], [target+3*D]):
            with self.assertRaises(ValueError):
                next_open(cal, T, opens)
        with self.assertRaises(ValueError):
            next_open(cal, T+timedelta(hours=3), [target])

    def test_snapshot(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            file = Path(tmp)/'snapshot'
            sha = freeze(file, b'abc')
            with self.assertRaises(FileExistsError):
                freeze(file, b'xyz')
            self.assertEqual(verified(file, sha), b'abc')
            file.write_bytes(b'xyz')
            with self.assertRaises(ValueError):
                verified(file, sha)

    def test_replay(self):
        result = audit()
        self.assertEqual(result, json.loads((HERE/'evidence.json').read_bytes()))
        self.assertEqual((result['capital'], result['orders'], result['alpha_found']),
                         (0, [], False))
        self.assertEqual(sum(map(len, result['history']['ids'].values())), 42)


if __name__ == '__main__':
    unittest.main()
