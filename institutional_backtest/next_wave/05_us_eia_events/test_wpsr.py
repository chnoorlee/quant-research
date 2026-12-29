from datetime import date
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import study as w

# Parser fixture only. No fixture enters the empirical run.
TEXT = ('Data for Week Ended: December 29, 2023 Release Date: January 4, 2024 '
        'U.S. commercial crude oil inventories (excluding those in the Strategic '
        'Petroleum Reserve) decreased by 1.0 million barrels from the previous week')
DAY, WEEK = date(2024,1,4),date(2023,12,29)


def test_vintage():
    assert w.parse(TEXT,DAY,WEEK)==-1
    assert w.parse(TEXT.replace('decreased','increased'),DAY,WEEK)==1
    for text in (TEXT+TEXT, TEXT.replace('January 4','January 5'),
                 TEXT.replace('29','28'),TEXT.replace('excluding','including')):
        with pytest.raises(ValueError):
            w.parse(text,DAY,WEEK)


def test_calendar():
    assert w.window(DAY)==tuple(date(2024,1,i) for i in (5,8,9))
    assert w.window(date(2024,1,10))[2]==date(2024,1,16)
    assert w.window(date(2024,3,27))[1:]==(date(2024,4,1),date(2024,4,2))


def test_cost():
    days = w.SESSIONS[:4]
    px = {d:{'XLE':1} for d in days}
    out = w.metrics([(days[1],days[2])],px,'XLE',10,days)
    assert out['net_pct']==pytest.approx(100*(.999/1.001-1))
    assert out['max_dd_pct']==out['net_pct']
    assert out['traded_sides']==2


def test_hash():
    with pytest.raises(ValueError):
        w.verify(Path(__file__),'bad')
