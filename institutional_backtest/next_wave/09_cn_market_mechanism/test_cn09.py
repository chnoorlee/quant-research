import unittest

from mechanism import replay, synthetic, fee


class TestCN09(unittest.TestCase):
    def setUp(self):
        self.s, self.c, self.d = synthetic()
        self.buy, self.sell, self.last = self.d.values()

    def check(self, expected):
        r = replay(self.s, self.c, self.d)
        self.assertEqual(r["status"], expected)
        return r

    def test_t_plus_one_and_cost(self):
        r = self.check("proxy_only")
        self.assertEqual((r["buy"], r["sell"]), tuple(self.c[1:3]))
        self.assertAlmostEqual(fee(1100, True, 5), 6.111)
        self.assertAlmostEqual(fee(20000, False, 0), 10.2)
        self.assertLess(r["net"]["0"], 0)
        self.assertEqual(list(r["net"].values()), sorted(r["net"].values(), reverse=True))

    def test_index(self):
        self.sell["index_open"] = 3030
        r = self.check("proxy_only")
        self.assertAlmostEqual(r["base_excess"], r["net"]["5"] - .01)

    def test_board(self):
        for b in ("STAR", "SZ_MAIN", "ChiNext", "BSE"):
            self.s["board"] = b
            self.check("outside")

    def test_status(self):
        for regime in ("risk", "special", "halt", "unlimited", "partial"):
            self.s["regime"] = regime
            self.check("outside")

    def test_official(self):
        self.s["upper"] = 1101
        self.check("no_event")
        self.s["upper"] = None
        self.check("data_blocked")

    def test_vintage(self):
        for at in ("18:00:01+08:00", "14:58:00+08:00", "16:00:00"):
            self.s["available"] = "2024-01-05T" + at
            self.check("data_blocked")

    def test_no_entry_retry(self):
        for patch in (dict(auction=1210), dict(auction=1209), dict(shares=99999),
                      dict(state="halt"), dict(state="no_auction")):
            self.buy.update(patch)
            self.check("missed_entry")

    def test_retry(self):
        self.sell["state"] = "halt"
        self.assertEqual(self.check("proxy_only")["sell"], self.c[-1])
        self.last["auction"] = 990
        self.assertEqual(self.check("data_blocked")["reason"], "open_position")

    def test_terminal(self):
        for action in ("split", "delist", None):
            self.sell["action"] = action
            self.check("data_blocked")

    def test_missing(self):
        del self.d[self.c[1]]
        self.check("data_blocked")

    def test_provenance(self):
        for field, value in (("auction", 1100.0), ("verified", False),
                             ("id", "OTHER"), ("index_open", float("nan"))):
            old = self.buy[field]
            self.buy[field] = value
            self.check("data_blocked")
            self.buy[field] = old

    def test_calendar(self):
        self.c.reverse()
        self.check("data_blocked")
