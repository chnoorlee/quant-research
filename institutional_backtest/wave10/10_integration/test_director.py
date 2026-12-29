import datetime as dt
import json
import unittest

import director as d


class Tests(unittest.TestCase):
    def setUp(self):
        policy = json.loads((d.HERE / "preregistration.json").read_bytes())
        self.facts = {k: True for group in policy["ordered_gates"].values() for k in group}
        self.facts.update({k: v[0] for bounds in d.BOUNDS.values() for k, v in bounds.items()})
        self.cn = {k: True for k in policy["CN"]}

    def state(self, **changes):
        return d.decide("US", "registered", self.facts | changes, (.01, .01))["state"]

    def test_self_report(self):
        self.assertEqual(self.state(), "PAUSE_FORWARD")

    def test_boundaries(self):
        for change in [dict(pbo=.51), dict(oos_loss_probability=.51), dict(net_sharpe=.49),
                       dict(drawdown_pct=25.1), dict(stress25_sharpe=-.01), dict(pbo=True),
                       dict(pbo=float("nan"))]:
            self.assertEqual(self.state(**change), "VETO_INFERENCE")
        for change in [dict(daily_corr=.979), dict(equity_gap_pct=3.01), dict(rejects=1)]:
            self.assertEqual(self.state(**change), "VETO_EXECUTION")
        self.assertEqual(self.state(capacity_above_plan=False), "VETO_RISK")
        self.assertEqual(self.state(known_at_close=False), "VETO_DATA")
        self.assertEqual(self.state(holdout_veto=False), "VETO_DESIGN")
        self.assertEqual(self.state(days=251), "VETO_FORWARD")

    def test_cn(self):
        r = d.decide("CN", "registered", self.facts, (0, 0))
        self.assertEqual(r["state"], "PAUSE_EXECUTION")
        self.assertEqual(set(r["matrix"]["EXECUTION"]["missing"]), set(self.cn))

    def test_no_resurrection(self):
        self.assertEqual(d.decide("US", "rejected", self.facts, (0, 0))["state"], "CLOSED")

    def test_multiplicity(self):
        self.assertEqual(d.adjust([.001, None, .01], 50), [(.003, .05), None, (.015, .5)])
        self.assertEqual(d.decide("US", "registered", self.facts, (.01, .05))["state"],
                         "VETO_INFERENCE")
        for p in [True, -1, float("nan"), 1.1]:
            with self.assertRaises(ValueError):
                d.adjust([p], 49)

    def test_real(self):
        r = d.snapshot(dt.date.today())
        self.assertEqual([x["state"] for x in r["rows"]].count("CLOSED"), 3)
        self.assertTrue(all(not x["alpha_found"] and x["capital"] == 0 for x in r["rows"]))
        self.assertEqual(len(r["rows"]), 9)

    def test_synthetic_chain(self):
        from forward import chain
        t = dt.date(2020, 1, 1)
        dates = []
        while len(dates) < 252:
            t += dt.timedelta(days=1)
            if t.weekday() < 5:
                dates.append(t.isoformat())
        head = freeze = "a" * 64
        rows = []
        for session in dates:
            row = dict(session=session, freeze=freeze, market="CN",
                       **dict.fromkeys(["targets", "orders", "fills", "costs"], "b" * 64))
            head = chain(head, row)
            rows.append(row)
        bundle = dict(freeze=freeze, anchor=head, market="CN", sessions=dates, records=rows,
                      frozen_after="2020-01-01", as_of=dates[-1])

        from hashlib import sha256
        custody = {k: bundle[k] for k in ("freeze", "anchor", "frozen_after", "as_of", "market")}
        custody["calendar_sha256"] = sha256(json.dumps(dates).encode()).hexdigest()

        def result(**patch):
            return d.decide("CN", "registered", self.facts | self.cn, (.01, .01),
                            forward=bundle | patch, custody=custody)
        self.assertEqual(result()["state"], "MANUAL_REVIEW_ONLY")
        self.assertFalse(result()["alpha_found"])
        self.assertEqual(result()["capital"], 0)
        for patch in [dict(anchor="c"*64), dict(records=rows[:-1]), dict(market="US"),
                      dict(sessions=dates[1:]), dict(sessions=[dates[1]] + dates[1:]),
                      dict(as_of=dates[-2]), dict(frozen_after=dates[0]),
                      dict(records=[rows[0] | {"freeze": "d"*64}] + rows[1:])]:
            self.assertEqual(result(**patch)["state"], "VETO_FORWARD")
        # Fully rehash a changed last record. The independent anchor must still veto.
        changed = rows[:-1] + [rows[-1] | {"costs": "e"*64}]
        new_head = freeze
        for row in changed:
            new_head = chain(new_head, row)
        self.assertEqual(result(records=changed, anchor=new_head)["state"], "VETO_FORWARD")
        self.assertFalse(d.check(bundle, "CN", 252))
        self.assertFalse(d.check(bundle, "CN", 252, custody | {"calendar_sha256": "e"*64}))
