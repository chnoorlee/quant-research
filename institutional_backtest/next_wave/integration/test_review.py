"""Synthetic negative controls only, no estimated performance."""
from pathlib import Path
import json
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review as app


class Regression(unittest.TestCase):
    def test_baseline_read_only(self):
        self.assertEqual(app.baseline(), 42)
        self.assertEqual({k: app.digest(app.ROOT / k) for k in app.PINS}, app.PINS)

    def test_registry(self):
        data = app.summarize()
        self.assertEqual(data["global_registered_trials"], 49)
        self.assertFalse(data["alpha_found"])
        self.assertEqual(data["verified_new_prospective_days"], 0)
        for market, n in [("US", 5), ("CN", 2)]:
            self.assertEqual(sum(r["trial"] for r in data["markets"][market]), n)
        if data["pending"]:
            with self.assertRaises(ValueError):
                app.summarize(complete=True)

    def test_complete_wave(self):
        data = app.summarize(complete=True)
        rows = data["markets"]["US"] + data["markets"]["CN"]
        self.assertEqual([r["global_bonferroni"] for r in rows if "raw_p" in r], [1, 1])
        self.assertEqual([r["status"] for r in rows if r["trial"]],
                         ["rejected", "insufficient", "rejected", "rejected",
                          "exploratory", "blocked", "blocked"])
        self.assertEqual(json.loads((app.HERE / "ledger.json").read_bytes()), data)

    def test_strict_json(self):
        for raw in ('{"x":1,"x":2}', '[NaN]', '[1e500]', '{"nested":{"alpha_found":true}}',
                    '{"live_ready":1}', '{"automatic_live_trading":"true"}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                app.strict_json(raw)


class Timing(unittest.TestCase):
    event = dict(published="2024-04-01T05:20:00Z", available="2024-04-01T06:59:00Z",
                 signal_close="2024-04-01T15:00:00+08:00", next_open="2024-04-02T01:30:00Z",
                 fill="2024-04-02T01:30:00Z", exit="2024-04-03T01:30:00Z",
                 long_only=True, tradable=True)

    def test_valid(self):
        app.audit_timing([self.event], "CN")

    def test_cn_rejections(self):
        for patch in (dict(available="2024-04-01T07:01:00Z"), dict(tradable=False),
                      dict(long_only=False), dict(exit="2024-04-02T02:00:00Z"),
                      dict(published="2024-04-01T07:00:00Z"), dict(fill="2024-04-02T01:29:00Z"),
                      dict(fill="2024-04-02T01:30:00")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                app.audit_timing([self.event | patch], "CN")

    def test_us_same_session(self):
        row = self.event | dict(signal_close="2024-04-01T20:00:00Z",
                                next_open="2024-04-01T21:00:00Z")
        with self.assertRaises(ValueError):
            app.audit_timing([row], "US")


class Release(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for name in app.REQUIRED:
            (self.folder / name).write_text(json.dumps({"id": "synthetic", "base": app.BASE}))
        (self.folder / "candidate_ledger.json").write_text('[{"id":"synthetic"}]')
        files = app.inventory(self.folder)
        self.reg = dict(id="synthetic", trial=True, registered="2024-01-01T00:00:00Z",
                        sha256=files["preregistration.json"])
        self.review = dict(files=files, completed="2024-01-02T00:00:00Z", selection="none",
                           sample="historical_exploratory", tests_passed=True, sources="fixture",
                           costs="not estimated", limitations="test only", test_command="unittest",
                           status="blocked", outcome="no data", evidence="candidate_ledger.json")

    def check(self, **patch):
        return app.check_review(self.folder, self.reg, self.review | patch, "US")

    def test_retain_failures(self):
        self.assertEqual(self.check()["status"], "blocked")
        self.assertEqual(self.check(status="rejected")["status"], "rejected")

    def test_veto(self):
        for patch in (dict(completed="2023-01-01T00:00:00Z"), dict(selection="confirmation"),
                      dict(sample="prospective"), dict(status="approved"), dict(tests_passed=False),
                      dict(costs=""), dict(evidence="../outside.json")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.check(**patch)

    def test_drift(self):
        (self.folder / "candidate_ledger.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.check()

    def test_missing_done(self):
        (self.folder / "WORKER_DONE.md").unlink()
        with self.assertRaises(ValueError):
            self.check()

    def test_secret_and_raw(self):
        for name, raw in [("raw.parquet", "x"), (".env", "x"), ("note.md", "?token=fixture")]:
            file = self.folder / name
            file.write_text(raw)
            with self.assertRaises(ValueError):
                app.inventory(self.folder)
            file.unlink()

    def test_symlink(self):
        (self.folder / "link.md").symlink_to(self.folder / "README.md")
        with self.assertRaises(ValueError):
            app.inventory(self.folder)


if __name__ == "__main__":
    unittest.main()
