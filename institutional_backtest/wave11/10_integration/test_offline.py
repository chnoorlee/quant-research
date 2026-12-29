from contextlib import redirect_stdout
from io import StringIO
import unittest
import offline as app


class Controls(unittest.TestCase):
    now = app.instant("2024-01-05T00:00:00Z")

    def test_markets(self):
        for market in app.MARKETS:
            values = app.synthetic(market)
            app.inspect_bundle(market, *values, self.now)
            with self.assertRaises(ValueError):
                app.inspect_bundle("CN" if market == "US" else "US", *values, self.now)

    def test_defaults(self):
        for args in [[], ["--synthetic", "opaque"], ["opaque"]]:
            buf = StringIO()
            with redirect_stdout(buf):
                self.assertEqual(app.main(args), 2)
            self.assertEqual(buf.getvalue(), "BLOCKED\n")
        self.assertEqual(app.local_preflight("US", b"", b"", {}), "BLOCKED")

    def test_extra_key_and_duplicate(self):
        with self.assertRaises(ValueError):
            app.decode(b'{"k":1,"k":1}')
        a, e, p = app.synthetic("US")
        extra = app.pack(app.decode(e) | {"opaque": "sentinel"})
        with self.assertRaises(ValueError):
            app.inspect_bundle("US", a, extra, p | {"evidence":app.digest(extra)}, self.now)

    def test_signoff(self):
        a, e, pins = app.synthetic("US")
        for v in [False, 1, "true", None]:
            obj = app.decode(a)
            obj["signoff"]["individual"] = v
            changed = app.pack(obj)
            ep = app.pack(app.decode(e) | {"approval":app.digest(changed)})
            with self.assertRaises(ValueError):
                app.inspect_bundle("US", changed, ep, dict(approval=app.digest(changed),
                                   evidence=app.digest(ep), session=pins["session"]), self.now)
        with self.assertRaises(ValueError):
            app.inspect_bundle("US", a, e, pins, app.instant("2024-02-01T00:00:00Z"))

    def test_schedule(self):
        a, e, pins = app.synthetic("CN")
        for patch in [{"next_open":"2024-01-02T07:30:00Z"}, {"calendar_verified":False},
                      {"close":"2024-01-02T07:01:00Z"}, {"next_open":"2024-01-06T01:30:00Z"}]:
            ep = app.pack(app.decode(e) | patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                app.inspect_bundle("CN", a, ep, pins | {"evidence":app.digest(ep)}, self.now)

    def test_receipt(self):
        a, e, pins = app.synthetic("US")
        for value in ["2024-01-02T21:00:01Z", "2024-01-02T00:59:59Z", "2024-01-02"]:
            doc = app.decode(e)
            doc["sources"]["stock"]["received"] = value
            ep = app.pack(doc)
            with self.assertRaises(ValueError):
                app.inspect_bundle("US", a, ep, pins | {"evidence":app.digest(ep)}, self.now)
        with self.assertRaises(ValueError):
            app.inspect_bundle("US", a, e+b" ", pins, self.now)

    def test_missing_and_forged_calendar(self):
        a, e, p = app.synthetic("CN")
        for day in ["2024-01-04", "2024-01-06"]:
            stamp = day+"T01:30:00Z"
            ep = app.pack(app.decode(e) | {"next_open":stamp})
            check = p | {"evidence":app.digest(ep)}
            if day.endswith("06"):
                check["session"] = ["CN", app.decode(e)["close"], stamp]
            with self.assertRaises(ValueError):
                app.inspect_bundle("CN", a, ep, check, self.now)
        d = app.decode(e)
        del d["sources"]["auction"]
        ep = app.pack(d)
        with self.assertRaises(ValueError):
            app.inspect_bundle("CN", a, ep, p | {"evidence":app.digest(ep)}, self.now)

    def test_cli_without_network(self):
        from unittest.mock import patch
        with patch("socket.socket", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            self.assertEqual(app.main(["--synthetic"]), 0)
        self.assertIn('"real_import":"BLOCKED"', out.getvalue())
