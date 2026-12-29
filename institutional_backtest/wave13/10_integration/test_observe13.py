"""Synthetic only. No production directory checks bypassed by the CLI."""
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe13 as o


class Timing(unittest.TestCase):
    def setUp(self):
        self.slot = o.calendar()[0]
        self.t = datetime.fromisoformat(self.slot["start"])
        self.headers = {"date":format_datetime(self.t), "content-type":"text/html"}
        self.body = (b"<pre>8:30 a.m. (ET) Friday, January 8, 2027 USDL-27-0011\n"
                     b"THE EMPLOYMENT SITUATION -- DECEMBER 2026</pre>")

    def check(self, data=None, **headers):
        return o.validate(self.slot, data or self.body, self.headers | headers, self.t, self.t)

    def test_slots(self):
        slots = o.calendar()
        self.assertEqual(len(slots), 12)
        self.assertEqual(len({s["reference"] for s in slots}), 12)
        self.assertEqual(slots[0]["start"][11:16], "13:31")
        self.assertEqual(slots[6]["start"][11:16], "12:31")

    def test_window(self):
        for seconds in (-1, 541):
            self.assertFalse(o.window(self.slot, self.t+timedelta(seconds=seconds)))
        self.assertTrue(o.window(self.slot, self.t+timedelta(seconds=540)))
        self.assertEqual(self.check()["elapsed_seconds"], 60)

    def test_outside_no_io(self):
        with self.assertRaisesRegex(ValueError, "no active"):
            o.observe(None, now=lambda:self.t-timedelta(seconds=1), read=self.fail)

    def test_stale(self):
        for h in [{"age":"1"}, {"date":format_datetime(self.t-timedelta(minutes=1))},
                  {"last-modified":format_datetime(self.t-timedelta(minutes=2))}]:
            with self.assertRaises(ValueError):
                self.check(**h)

    def test_body(self):
        for b in [self.body+b" USDL-27-0012", self.body.replace(b"DECEMBER", b"NOVEMBER"),
                  self.body.replace(b"8:30", b"9:30"), self.body+self.body]:
            with self.assertRaises(ValueError):
                self.check(b)

    def test_comment(self):
        with self.assertRaises(ValueError):
            self.check(b"<html><div>Access unavailable</div><!-- "+self.body+b" --></html>")

    def test_script(self):
        with self.assertRaises(ValueError):
            self.check(b"<script>"+self.body+b"</script>")

    def test_release_year(self):
        with self.assertRaises(ValueError):
            self.check(self.body.replace(b"USDL-27", b"USDL-26"))

    def test_git_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/".git").mkdir()
            with self.assertRaisesRegex(ValueError, "non-Git"):
                o.observe(root, now=lambda:self.t, read=self.fail)

    def test_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            # Synthetic temporary directories can have unrelated Git ancestors.
            orig = Path.exists
            outside = {p/".git" for p in root.parents}
            with patch.object(Path, "exists", lambda p: False if p in outside else orig(p)):
                result = o.observe(root, now=lambda:self.t, read=lambda:(self.body, self.headers))
                self.assertFalse(result["external_witness"])
                self.assertEqual(result["verified_days"], 0)
                with self.assertRaises(FileExistsError):
                    o.observe(root, now=lambda:self.t, read=self.fail)


if __name__ == "__main__":
    unittest.main()
