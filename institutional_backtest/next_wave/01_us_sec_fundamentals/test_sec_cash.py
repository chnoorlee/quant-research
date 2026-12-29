import pandas as pd
import pytest
from filings import parse, CFO, NI
from study import asof, simulate, run


def sample():
    row = dict(form='10-K', fp='FY', start='2019-01-01', end='2019-12-31',
               filed='2020-02-10', accn='a')
    data = {}
    for tag, value in [(NI, 8), (CFO, 10), ('Assets', 100)]:
        entry = dict(row, val=value)
        if tag == 'Assets':
            del entry['start']
        data[tag] = {'units':{'USD':[entry]}}
    return {'facts':{'us-gaap':data}}


def test_exclusive_and_stale():
    sub = {'a':('10-K','2020-02-10','2019-12-31','2020-02-10T23:45:00-05:00')}
    rows = list(parse(sample(), sub))
    assert asof(rows,'2020-02-11') is None
    assert asof(rows,'2020-02-12')['score'] == .02
    assert asof(rows,'2021-07-31') is None
    assert list(parse(sample(), {})) == []
    assert list(parse(sample(), None))[0]['cutoff'] == '2020-02-17'


@pytest.mark.parametrize('field,value', [('accn','b'),('start','2019-01-02'),
                                        ('form','10-K/A'), ('start','2019-10-01')])
def test_incompatible_flows(field,value):
    facts = sample()
    facts['facts']['us-gaap'][CFO]['units']['USD'][0][field] = value
    assert not list(parse(facts,None))


def test_reprints_and_conflicts():
    facts = sample()
    for tag, data in facts['facts']['us-gaap'].items():
        values = data['units']['USD']
        values.append(dict(values[0], accn='z', filed='2021-02-10', val=42))
    assert [r['score'] for r in parse(facts,None)] == [.02]
    flows = facts['facts']['us-gaap'][CFO]['units']['USD']
    flows.append(dict(flows[0],val=33))
    assert not list(parse(facts,None))


def test_cost_drift_and_terminal():
    a = dict(top=['A','B'],gross=pd.Series({'A':2.,'B':1.}),year=2013)
    b = dict(a,year=2014)
    result = simulate([a,b],'top',10)
    assert result.L1.tolist() == pytest.approx([1, 4/3])
    assert result.net.tolist() == pytest.approx([.999*1.5-1,(1-.001/3)*1.5*.999-1])


def test_no_data_no_returns():
    report, status = run({})
    assert status == 'insufficient_data'
    assert not report['splits']


def test_nw():
    from study import nw1
    assert nw1(pd.Series([1,2,3])) is None
    assert nw1(pd.Series([1,2,3,4,5])) == pytest.approx(14**.5 / 5)


def test_real_replay_if_cached():
    import json
    from pathlib import Path
    if not Path('.scores.json').exists():
        pytest.skip('local derived cache unavailable')
    panel = json.loads(Path('.scores.json').read_text())
    report, status = run(panel)
    assert status == 'rejected'
    assert all(x['accepted'] for rows in panel.values() for x in rows)
    assert [r['n'] for r in report['coverage']] == [8,9,7,6,6,7,9,9,9,9,9,9,9]
    assert report['splits']['validation']['excess10_mean'] == pytest.approx(-.0368696134)
