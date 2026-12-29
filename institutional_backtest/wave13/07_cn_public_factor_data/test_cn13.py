import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate13 as g
from notice13 import classify
sys.path.pop(0)


def fake(s):
    return dict(id=s,definition="CH3_VMG",months=g.MONTHS,
                **dict.fromkeys(g.FLAG,True),**dict.fromkeys(g.TEXT,s),
                method_hash="e"*64,license_hash="f"*64,release_manifest_hash=s*64,series_hash=s*64)


class Controls(unittest.TestCase):
    def test_actual(self):
        r = g.report()
        self.assertEqual(r["metadata_pairs_for_review"],[])
        self.assertIsNone(r["performance"])
        self.assertEqual(r["full_page_marker_checks"],2)

    def test_distinct(self):
        self.assertEqual(g.pairs([fake("a"),fake("b")]),[["a","b"]])

    def test_alias(self):
        self.assertFalse(g.pairs([fake("a"),fake("b")|{"producer":" A "}]))

    def test_shared(self):
        for k in ("input_family","producer","implementation","series_hash"):
            self.assertFalse(g.pairs([fake("a"),fake("b")|{k:fake("a")[k]}]))

    def test_unverified(self):
        for flag in g.FLAG:
            self.assertTrue(g.reasons(fake("a")|{flag:"true"}))

    def test_not_same(self):
        self.assertTrue(g.reasons(fake("a")|{"definition":"HML"}))
        self.assertTrue(g.reasons(fake("a")|{"months":g.MONTHS[1:]}))

    def test_html_script(self):
        self.assertEqual(classify(b"<script>USD</script>ABC",["USD","ABC"]),["ABC"])

    def test_future(self):
        r={"month":"2027-01","observed_utc":"2027-02-04T08:00:00Z","sha256":"e"*64}
        freeze="2026-12-29T05:00:00Z"
        self.assertFalse(g.forward_check([r],freeze)["external_witness_verified"])
        for bad in [r|{"month":"2026-12"},r|{"month":"2027-02"},
                    r|{"observed_utc":"2027-03-04T12:00:00"}]:
            with self.assertRaises(ValueError):
                g.forward_check([bad],freeze)
        with self.assertRaises(ValueError):
            g.forward_check([r,r|{"observed_utc":"2027-03-04T12:00:00Z",
                                   "sha256":"f"*64}],freeze)

    def test_gap(self):
        r={"month":"2027-02","observed_utc":"2027-03-04T08:00:00Z","sha256":"e"*64}
        with self.assertRaises(ValueError):
            g.forward_check([r],"2026-12-29T05:00:00Z")

    def test_manifest_only(self):
        a,b = fake("a"),fake("b")
        del a["series_hash"],b["series_hash"]
        self.assertTrue(g.pairs([a,b]))
        b["implementation"]="Ａ"
        self.assertFalse(g.pairs([a,b]))

    def test_same_source_id(self):
        with self.assertRaises(ValueError):
            g.pairs([fake("a"),fake("b")|{"id":"A"}])

    def test_design_floor(self):
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from sensitivity13 import threshold
        sys.path.pop(0)
        with self.assertRaises(ValueError):
            threshold(59,.1)
        self.assertGreater(threshold(100,.1)["required_monthly_mean_bp"],
                           threshold(60,.1)["required_monthly_mean_bp"])


if __name__ == "__main__":
    unittest.main()
