import json
from datetime import date, datetime, timedelta
from pathlib import Path
import pytest
from audit import DOCS, qualifies, parse
from execution import window, lot_return

# Artificial inputs only for unit tests.
sessions = [date(2025, 1, 3) + timedelta(days=i) for i in (0, 3, 4, 5, 6, 7, 10, 11)]
stamp = datetime.fromisoformat("2025-01-02T17:00:00+00:00")


def records():
    return {
        d: dict(
            open=10, lower=8, upper=12, halt=False, listed_action_free_verified=True
        )
        for d in sessions
    }


def test_coverage():
    audit = json.loads(Path(__file__).with_name("evidence.json").read_text())
    src = audit["sources"]
    assert src["crosscheck"]["sha256"] == src["000858_2024"]["sha256"]
    for k in DOCS:
        m = src["meta_" + k]
        assert m["midnight"] and m["storage_absent"]
        assert m["matches"] == 1 and m["query_count"] == m["page_count"] + src.get(
            "second_" + k, {}
        ).get("page_count", 0)
        assert src["alt_" + k]["positive_opens"] == 40
    assert audit["parsed"] == 4 and audit["qualifying"] == 3
    assert audit["performance"] is None and audit["executable_events"] == 0


@pytest.mark.parametrize(
    "labels,expected", [("调整前调整后", 3000), ("调整后调整前", 2000)]
)
def test_columns(labels, expected):
    nums = "4,000.00 2,000.00 3,000.00 1,000.00 1,000.00"
    body = f"600519 2023年年度报告摘要 单位：元 2023年 2022年 {labels} 营业收入归属于上市公司股东的净利{nums}润归属于上市公司扣非经营活动产生的现金流量净额{nums}加权平均净资"
    assert parse("600519_2023", body) == (4000, expected, 4000)
    with pytest.raises(ValueError):
        parse("000858_2023", body)


def test_formula():
    assert qualifies(2, 1, 2)
    assert not any(qualifies(*v) for v in [(2, 2, 3), (2, 0, 3), (2, 1, 1)])


def test_time():
    assert window(stamp, sessions, verified=True) == sessions[1:]
    for t, ok in [
        (stamp, False),
        (stamp.replace(tzinfo=None), True),
        (stamp.replace(hour=16), True),
    ]:
        with pytest.raises(ValueError):
            window(t, sessions, verified=ok)


def test_cost():
    r = records()
    assert lot_return(sessions[1:], r) == pytest.approx(993.99 / 1005.51 - 1)
    assert lot_return(sessions[1:], r, 0) > lot_return(sessions[1:], r, 50)


def test_limits_exit_and_actions():
    r = records()
    r[sessions[2]]["open"] = 12
    assert lot_return(sessions[1:], r) is None
    r = records()
    r[sessions[-1]]["halt"] = True
    with pytest.raises(ValueError, match="exit"):
        lot_return(sessions[1:], r)
    r[sessions[3]]["listed_action_free_verified"] = False
    with pytest.raises(ValueError, match="action"):
        lot_return(sessions[1:], r)
