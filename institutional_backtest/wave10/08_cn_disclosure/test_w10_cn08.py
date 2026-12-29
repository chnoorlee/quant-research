"""Real archived replay plus artificial negative controls only."""

import sys, json
from pathlib import Path
from datetime import date
import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from gate08 import review, release_errors, sessions
from cn08_panel import select

sys.path.pop(0)


def read(p):
    return json.loads((ROOT / p).read_text())


def inputs():
    return (
        read("observations.json"),
        read("calendar.json")["checks"],
        read("../../next_wave/08_cn_disclosure/evidence.json")["sources"],
        read("corrections.json")["checks"],
    )


def test_real():
    r = review(*inputs())
    assert r == read("audit.json")
    assert r["eligible"] == 0 and r["performance"] is None
    assert sum(x.get("prior_matches", False) for x in r["rows"]) == 4
    assert all("DATE_ONLY" in x["reasons"] for x in r["rows"])
    assert sum(x["delay_days"] > 1 for x in r["rows"]) == 9


def test_revision():
    rows = [
        dict(title="2023年年度报告摘要", id="1"),
        dict(title="2023年年度报告摘要（修订）", id="2"),
        dict(title="2023年半年度报告摘要", id="3"),
    ]
    m, r, a = select(rows, 2023)
    assert len(m) == 1 and r == ["2"] and a == ["1", "2"]


def test_receipt():
    row = dict(stamp="2024-04-03T17:00:00+08:00", key="x", sha256="b" * 64, id="2")
    assert release_errors(row, dict(row, chain_complete=True)) == []
    assert "NO_BOUND_RECEIPT" in release_errors(row, dict(row, id="3"))
    assert "DATE_ONLY" in release_errors(dict(row, stamp="2024-04-03T00:00:00+08:00"))


def test_calendar():
    c = inputs()[1]
    assert sessions(date(2024, 4, 29), c)[1] == date(2024, 5, 6)
    assert sessions(date(2025, 4, 3), c)[0] == date(2025, 4, 7)
    c["sz2024-05"] = "1" * 31
    with pytest.raises(ValueError):
        sessions(date(2024, 4, 30), c)


def test_drift():
    data, c, p, e = inputs()
    data["events"][0]["sha256"] = "fake"
    e["600519"]["annual_flags"] = ["1"]
    assert {"PDF_UNBOUND", "BYTE_DRIFT", "CORRECTION_REVIEW"} <= set(
        review(data, c, p, e)["rows"][0]["reasons"]
    )
    data["events"].pop()
    with pytest.raises(ValueError):
        review(data, c, p, e)
