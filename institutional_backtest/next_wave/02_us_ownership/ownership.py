"""Frozen 2024Q1 Form 4 event diagnostic. Run from this directory."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from math import isfinite
from pathlib import Path
import re
from statistics import mean, median
import zipfile

CACHE = Path('../../data_cache')
ZIP = Path('.local/2024q1_form345.zip')
CIKS = dict(pair.split('/') for pair in """
CRM/1108524 MRK/310158 MSFT/789019 AAPL/320193 CSCO/858877 META/1326801
PEP/77476 JNJ/200406 HD/354950 NFLX/1065280 ORCL/1341439 TSLA/1318605
AMD/2488 KO/21344 ADBE/796343 JPM/19617 COST/909832 AVGO/1730168
PG/80424 ABBV/1551152 UNH/731766 XOM/34088 MA/1141391 WMT/104169
AMZN/1018724 NVDA/1045810 V/1403161 BAC/70858
""".split())
LIMIT = Decimal('0.05')


def rows(z, table):
    with io.TextIOWrapper(z.open(table + '.tsv'), encoding='utf-8-sig') as stream:
        yield from csv.DictReader(stream, delimiter='\t', quoting=csv.QUOTE_NONE)


def submissions(records, universe, counts):
    out = {}
    for row in records:
        symbol = row['ISSUERTRADINGSYMBOL']
        if symbol not in universe:
            continue
        filed = datetime.strptime(row['FILING_DATE'], '%d-%b-%Y').date()
        if not '2024-01-01' <= filed.isoformat() <= '2024-03-31':
            continue
        if row['DOCUMENT_TYPE'] != '4':
            counts['excluded_4A'] += int(row['DOCUMENT_TYPE'] == '4/A')
            continue
        if CIKS.get(symbol) != row['ISSUERCIK'].lstrip('0'):
            raise ValueError('unverified CIK ' + symbol)
        key = row['ACCESSION_NUMBER']
        if out.setdefault(key, (symbol, filed)) != (symbol, filed):
            raise ValueError('conflicting accession')
    counts['originals'] = len(out)
    counts['original_issuers'] = len({s for s, _ in out.values()})
    return out


def fractions(records, subs, counts):
    grouped = defaultdict(dict)
    for r in records:
        key = r['ACCESSION_NUMBER']
        if key not in subs or r['TRANS_CODE'] != 'S':
            continue
        counts['sale_rows'] += 1
        title = r['SECURITY_TITLE'].lower().strip()
        if (r['DIRECT_INDIRECT_OWNERSHIP'] != 'D' or r['TRANS_ACQUIRED_DISP_CD'] != 'D'
                or not re.search(r'\bcommon stock\b|^common$', title)):
            counts['excluded_type'] += 1
            continue
        try:
            sold, price, post = (Decimal(r[k]) for k in
                                 ('TRANS_SHARES', 'TRANS_PRICEPERSHARE', 'SHRS_OWND_FOLWNG_TRANS'))
            if not all(x.is_finite() for x in (sold, price, post)) or min(sold, price) <= 0 or post < 0:
                raise ValueError()
            order = int(r['NONDERIV_TRANS_SK'])
        except (InvalidOperation, ValueError):
            counts['invalid_rows'] += 1
            continue
        identity = (title, r['TRANS_DATE'], sold, price, post)
        if identity in grouped[key]:
            counts['duplicate_rows'] += 1
        grouped[key][identity] = min(order, grouped[key].get(identity, order))
    counts['sale_filings'] = len(grouped)
    for key, trades in grouped.items():
        total = sum(t[2] for t in trades)
        final = max(trades, key=trades.get)[4]
        yield (*subs[key], total / (total + final), key)


def schedule(filings, days, counts):
    daily = defaultdict(list)
    for symbol, filed, fraction, key in filings:
        signal = bisect_right(days, filed)
        if signal + 21 >= len(days):
            raise ValueError('incomplete calendar')
        daily[signal, symbol].append((fraction, key))
    busy = {}
    for (signal, symbol), values in sorted(daily.items()):
        counts['same_close_collapsed'] += len(values) - 1
        entry, exit_day = signal + 1, signal + 21
        if entry < busy.get(symbol, 0):
            counts['overlap_removed'] += 1
            continue
        busy[symbol] = exit_day
        fraction, key = max(values)
        yield symbol, entry, exit_day, fraction <= LIMIT, key


def relative(symbol, start, end, universe, opens, volumes):
    ratios = {}
    for s in universe:
        for i in (start, end):
            for data in (opens, volumes):
                x = data[s][i]
                if x is None or not isfinite(x) or x <= 0:
                    return None
        ratios[s] = opens[s][end] / opens[s][start]
    return ratios[symbol], mean(ratios.values())


def net(ratio, bps):
    return ratio * (10000 - bps) / (10000 + bps) - 1


def summarize(events):
    result = dict(events=len(events), issuers=len({e[0] for e in events}),
                  entry_dates=len({e[1] for e in events}))
    if not events:
        return result
    result['median_gross_excess'] = median(a-b for _, _, _, a, b in events)
    for cost in (0, 5, 10, 25, 50):
        own = mean(net(a, cost) for _, _, _, a, _ in events)
        ew = mean(net(b, cost) for _, _, _, _, b in events)
        result[str(cost)] = dict(net=own, ew_net=ew, excess=own-ew)
    return result


def run(path):
    import pyarrow.parquet as pq
    sources = [path, CACHE/'manifest.json', CACHE/'open.parquet', CACHE/'volume.parquet']
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    if hashes != json.loads(Path('manifest.json').read_text())['input_sha256']:
        raise ValueError('source drift')
    universe = json.loads(sources[1].read_text())['requested_symbols']
    counts = Counter(missing_pairs=0, duplicate_rows=0, invalid_rows=0)
    with zipfile.ZipFile(path) as z:
        subs = submissions(rows(z, 'SUBMISSION'), universe, counts)
        filings = list(fractions(rows(z, 'NONDERIV_TRANS'), subs, counts))
    opens, volumes = [pq.read_table(p).to_pydict() for p in sources[2:]]
    days = [x.date() for x in opens['Date']]
    if days != sorted(set(days)) or opens['Date'] != volumes['Date']:
        raise ValueError('calendar mismatch')
    # Guard against complete-case gaps in the upstream price panel.
    jan = date(2024, 1, 1)
    may = date(2024, 5, 1)
    holidays = {'2024-01-01', '2024-01-15', '2024-02-19', '2024-03-29'}
    expected = [d for d in (jan + timedelta(days=i) for i in range((may-jan).days))
                if d.weekday() < 5 and d.isoformat() not in holidays]
    if [d for d in days if jan <= d < may] != expected:
        raise ValueError('2024 Jan-Apr session gap')
    events, accessions = [], []
    for s, i, j, selected, key in schedule(filings, days, counts):
        pair = relative(s, i, j, universe, opens, volumes)
        if pair is None:
            counts['missing_pairs'] += 1
            continue
        events.append((s, i, selected, *pair))
        accessions.append(key)
    simple = summarize(events)
    candidate = summarize([e for e in events if e[2]])
    for group, sample in [(simple, events), (candidate, [e for e in events if e[2]])]:
        if sample:
            group['entry_range'] = [str(f(days[e[1]] for e in sample)) for f in (min, max)]
            group['largest_issuer_count'] = max(Counter(e[0] for e in sample).values())
        if group['issuers'] > 1:
            loo = [mean(net(a, 10) - net(b, 10) for s, _, _, a, b in sample if s != omit)
                   for omit in {e[0] for e in sample}]
            group['leave_one_issuer_out_excess_range_10'] = [min(loo), max(loo)]
    decision = 'INSUFFICIENT'
    if candidate['events'] and (candidate['10']['excess'] <= max(0, simple['10']['excess'])
                                or candidate['25']['excess'] <= 0):
        decision = 'REJECT'
    elif candidate['issuers'] >= 30 and not counts['missing_pairs']:
        decision = 'EXPLORATORY_ONLY'
    return dict(counts=counts, all_sales=simple, retention=candidate, decision=decision,
                representative_accessions=accessions)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', type=Path, default=ZIP)
    args = parser.parse_args()
    print(json.dumps(run(args.archive), indent=2, sort_keys=True))
