"""Synthetic reviewer fixtures only. No quotes, accounts, or network."""
import json
import unittest
from datetime import datetime, timezone, timedelta, date
from hashlib import sha256
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review12 as r
from overlap import overlap
from capacity12 import design_limits, max_blocks
from intake import intake, reconcile
from budget import adjust, ALPHA, feasibility


class Budget(unittest.TestCase):
    def test_power(self):
        x = feasibility()
        self.assertEqual(x["min_plus_one_resamples"], 1180)
        self.assertEqual(x["min_all_positive_blocks"], 11)
        self.assertEqual(x["illustrative_independent_blocks"], 398)
        self.assertEqual(x["positive_required"], 231)

    def test_ties_and_missing(self):
        a, b, c = adjust([.001, .001, None])
        self.assertEqual(a, b)
        self.assertEqual(float(a[0]), .0045)
        self.assertEqual(float(a[1]), .059)
        self.assertEqual(c, (1, 1))
        self.assertGreater(a[1], ALPHA)

    def test_invalid(self):
        for p in [True, "0.0", -1, 2, float("inf"), float("nan")]:
            with self.assertRaises(ValueError):
                adjust([p])

    def test_pins(self):
        rules, ids = r.baseline()
        self.assertEqual((rules["prior"], len(ids)), (50, 8))
        with self.assertRaises(ValueError):
            r.pinned(r.HERE / "preregistration.json", "0"*64)

    def test_duplicate_json(self):
        with self.assertRaises(ValueError):
            json.loads('{"01":[],"01":[]}', object_pairs_hook=r.unique)


class Dependence(unittest.TestCase):
    item = dict(issuer="testA", plan="p", first="2027-01-01", last="2027-01-05", leg="event")

    def test_same_plan_disjoint_dates(self):
        second = dict(self.item, first="2027-02-01", last="2027-02-05")
        result = overlap([self.item], [second])
        self.assertEqual(result["shared_plans"], 1)
        self.assertEqual(result["concurrent_pairs"], 0)
        self.assertEqual(result["status"], "cluster_review")

    def test_control_boundary(self):
        second = dict(self.item, first="2027-01-05", leg="control")
        result = overlap([self.item], [second])
        self.assertEqual(result["overlapping_issuer_pairs"], 1)
        self.assertEqual(result["shared_plans"], 0)

    def test_shared_calendar(self):
        result = overlap([self.item], [dict(self.item, issuer="testB")])
        self.assertEqual(result["concurrent_pairs"], 1)
        self.assertEqual(result["shared_issuers"], 0)
        self.assertFalse(result["independent"])

    def test_absent(self):
        self.assertEqual(overlap([], [])["status"], "unknown")
        with self.assertRaises(ValueError):
            overlap([self.item, self.item], [])


class Registration(unittest.TestCase):
    def test_ledger(self):
        projection = reconcile(intake())
        self.assertEqual(projection["overflow"], ["02"])
        self.assertEqual(projection["total"], 58)
        self.assertEqual(projection["denominator"], 59)
        self.assertEqual([len(v) for v in projection["markets"].values()], [6, 2])
        for rows in projection["markets"].values():
            for item in rows:
                self.assertIsNone(item["observed_p"])
                self.assertEqual(item["state"], "budget_halt")

    def test_remove_conditional(self):
        data = intake()
        data["packets"]["02"]["attempts"].pop()
        with self.assertRaises(ValueError):
            reconcile(data)

    def test_mutate_proposal(self):
        data = intake()
        data["packets"]["08"]["attempts"][0]["proposal_sha256"] = "1"*64
        with self.assertRaises(ValueError):
            reconcile(data)

    def test_upper_bounds(self):
        limits = design_limits()
        self.assertEqual(limits["weekday_ceiling"]["upper_bound"], 12)
        self.assertEqual([t["maximum"] for t in limits["tests"]], [2, 4, 4, 16])
        self.assertTrue(all(t["impossible_in_pilot"] for t in limits["tests"]))
        with self.assertRaises(ValueError):
            max_blocks("2026-10-11", "2026-10-10", 1)

    def test_time(self):
        for when in ("2026-12-01", "2026-12-01T01:01:00+08:00", "20261201T020202Z"):
            with self.assertRaises(ValueError):
                r.instant(when)

    def test_snapshots(self):
        self.assertEqual(json.loads((r.HERE/"decision.json").read_bytes()), design_limits())
        self.assertEqual(json.loads((r.HERE/"intake_report.json").read_bytes()), reconcile(intake()))


class Audit(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2030, 1, 2, tzinfo=timezone.utc)
        self.packets = {k: dict(attempts=[], exclusions=[]) for k in r.baseline()[0]["slots"]}
        self.batch = dict(as_of="2030-01-01T00:00:00Z", packets=self.packets)
        self.facts = {k: True for stage in r.POLICY["ordered_gates"].values() for k in stage}
        self.facts.update(pbo=.5, oos_loss_probability=.5, net_sharpe=.5, stress25_sharpe=0,
                          drawdown_pct=25, daily_corr=.98, equity_gap_pct=3, rejects=0,
                          days=252, forward_return=0, forward_sharpe=.5, forward_stress25=0,
                          forward_drawdown_pct=25)
        self.row = dict(id="synthetic_a", status="independent", p=.0001, facts=self.facts,
                        registered="2027-01-01T00:00:00Z", first_access="2027-01-10T00:00:00Z",
                        result_at="2027-02-01T00:00:00Z", sample="unseen_history",
                        rule_sha256="a"*64, evidence_sha256="b"*64)
        self.packets["01"]["attempts"].append(self.row)
        self.custody = None

    def seal(self):
        return {k: dict(sha256=r.digest([r.digest([r.LOCK, self.batch]), k]), independent_reconciliation=True,
                        custody=self.custody, history_approved_at="2027-02-01T12:00:00Z")
                for k in self.packets}

    def evaluate(self):
        return r.evaluate(self.batch, self.seal(), self.now)

    def us(self):
        return self.evaluate()["markets"]["US"][0]

    def test_external_required(self):
        result = r.evaluate(self.batch, {}, self.now)
        self.assertEqual(len(result["pending"]), 9)
        self.assertEqual(result["markets"]["US"][0]["bonferroni"], 1)

    def test_change_after_review(self):
        pins = self.seal()
        self.row["p"] = .00001
        self.assertEqual(len(r.evaluate(self.batch, pins, self.now)["pending"]), 9)

    def test_no_holdout_reuse(self):
        for kind in ("seen", "synthetic", "development"):
            self.row["sample"] = kind
            self.assertFalse(self.us()["historical_screen"])

    def test_lookahead(self):
        self.row["registered"] = self.row["first_access"]
        self.assertIsNone(self.us()["eligible_p"])

    def test_budget(self):
        self.packets["01"]["attempts"].extend(dict(id=str(i), status="blocked") for i in range(9))
        result = self.evaluate()
        self.assertEqual((result["total"], result["denominator"]), (60, 60))
        self.assertEqual(self.us()["state"], "budget_halt")

    def test_closed(self):
        self.row["status"] = "rejected"
        self.assertEqual(self.us()["state"], "closed")
        self.assertEqual(self.evaluate()["total"], 51)

    def test_old(self):
        self.row["id"] = "w10_04_cnms_close_lag1"
        self.assertFalse(self.us()["historical_screen"])

    def test_cn_execution(self):
        self.packets["09"]["attempts"].append(self.packets["01"]["attempts"].pop())
        self.assertEqual(self.evaluate()["markets"]["CN"][0]["state"], "execution_review")
        self.facts.update(dict.fromkeys(r.POLICY["CN"], True))
        self.assertEqual(self.evaluate()["markets"]["CN"][0]["state"], "paper_review")

    def test_limits(self):
        for key, value in (("pbo", .51), ("drawdown_pct", 25.01), ("stress25_sharpe", -.01),
                           ("development_only", 1), ("holdout_veto", False),
                           ("known_at_close", False), ("net_sharpe", True)):
            old = self.facts[key]
            self.facts[key] = value
            self.assertFalse(self.us()["historical_screen"])
            self.facts[key] = old
        for key, value in (("daily_corr", .979), ("rejects", False), ("next_open", False),
                           ("capacity_above_plan", False), ("borrow_or_long_only", False)):
            old = self.facts[key]
            self.facts[key] = value
            self.assertFalse(self.us()["execution_screen"])
            self.facts[key] = old

    def test_replay(self):
        item = dict(kind="replay", id="copy", parent="w10_04_cnms_close_lag1")
        self.packets["04"]["exclusions"].append(item)
        self.assertEqual(self.evaluate()["total"], 51)
        item["parent"] = "unknown"
        self.assertEqual(self.evaluate()["total"], 52)

    def paper(self, start="2027-02-02"):
        d = date.fromisoformat(start)
        head = self.row["rule_sha256"]
        b = dict(freeze=head, market="US", frozen_after=start, as_of="2029-12-31")
        sessions, rows = [], []
        while len(rows) < 252:
            d += timedelta(days=1)
            if d.weekday() < 5:
                sessions.append(d.isoformat())
                row = dict(freeze=b["freeze"], market="US", session=sessions[-1],
                           **{k: r.digest([sessions[-1], k]) for k in
                              ("targets", "orders", "fills", "costs")})
                rows.append(row)
                head = r.check_chain.__globals__["chain"](head, row)
        b["anchor"] = head
        self.custody = dict(b, calendar_sha256=sha256(json.dumps(sessions).encode()).hexdigest())
        self.row["paper"] = dict(b, sessions=sessions, records=rows)

    def test_manual_only(self):
        self.paper()
        self.assertEqual(self.us()["state"], "manual_review_only")
        self.assertFalse(self.evaluate()["alpha_found"])
        self.assertEqual(self.evaluate()["capital"], 0)
        self.row["paper"]["records"][1]["fills"] = "e"*64
        self.assertFalse(self.us()["paper_screen"])

    def test_days(self):
        self.assertFalse(self.us()["paper_screen"])
        self.paper()
        self.facts["days"] = 251
        self.assertFalse(self.us()["paper_screen"])

    def test_paper_backfill(self):
        self.paper("2027-01-02")
        self.assertFalse(self.us()["paper_screen"])

    def test_duplicate_identity(self):
        self.packets["02"]["attempts"].append(dict(self.row, status="rejected"))
        self.assertFalse(self.us()["historical_screen"])

    def test_disguised_duplicate(self):
        self.packets["02"]["attempts"].append(dict(self.row, id="renamed"))
        self.assertFalse(self.us()["historical_screen"])


if __name__ == "__main__":
    unittest.main()
