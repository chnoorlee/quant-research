"""Conservative, simultaneous review of *synthetic* counts only."""
from itertools import product
from math import expm1, log, floor
from oracle15 import interval

SIZE = 1/1380
# axes: stream, length, process, method, endpoint
AXES = {"01": (2, 2, 6, 4, 9), "06": (2, 2, 8, 4, 8)}


def summarize(role, records):
    axes = AXES[role]
    expected = set(product(*(range(d) for d in axes)))
    tail = .02/(2 * len(expected))
    cells = {}
    for key, x, n in records:
        if any(type(t) is not int for t in key) or key not in expected:
            raise ValueError("unexpected or repeated cell")
        expected.remove(key)
        if n != (32768 if role == "06" and key[0] == 0 else 65536):
            raise ValueError("changed sample")
        lo, hi = interval(x, n, tail)
        cells[key] = (lo, hi)
    if expected:
        raise ValueError("missing cell")
    groups = []
    for length, method in product(range(2), range(4)):
        subset = {k:v for k,v in cells.items() if (k[1],k[3]) == (length,method)}
        null = {k:v for k,v in subset.items() if k[-1]<7}
        power = {k:v for k,v in subset.items() if k[-1] == axes[-1]-1}
        upper = max(v[1] for v in null.values())
        lower = min(v[0] for v in power.values())
        failures = sum(v[0] >= SIZE for v in null.values())
        clear = sum(v[1] < SIZE for v in null.values())
        groups.append(dict(length=length, method=method, null_total=len(null), clear=clear,
                           violations=failures, unresolved=len(null)-clear-failures,
                           max_upper=upper, max_lower=max(v[0] for v in null.values()),
                           worst_key=min(k for k,v in null.items() if v[1]==upper),
                           power_min_lower=lower, size_pass=upper<SIZE,
                           power_pass=lower>=.8 if role=="01" else None))
    return dict(role=role, intervals=len(cells), tail=tail, groups=groups,
                zero_hit_min=floor(log(tail)/log(1-SIZE))+1,
                zero_hit_upper={str(n):-expm1(log(tail)/n) for n in [32768,65536]})
