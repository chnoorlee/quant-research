"""Predeclared historical diagnostic only. Caller must audit event coverage separately."""
from collections import defaultdict
from datetime import date
from math import fsum, isfinite
from random import Random
from statistics import fmean


def probability(xs):
    """One-sided centered moving-block bootstrap on equal-weight signal dates."""
    n=len(xs)
    if n<60 or len(set(xs))<2 or not all(isfinite(x) for x in xs):
        raise ValueError("insufficient or degenerate")
    mean=fmean(xs)
    centered=[x-mean for x in xs]
    # Every starting position of a full non-circular block is equally likely.
    starts=n-9
    blocks=[fsum(centered[i:i+10]) for i in range(starts)]
    m,tail=divmod(n,10)
    ends=[fsum(centered[i:i+tail]) for i in range(starts)]
    rng=Random(1209)
    count=0
    for _ in range(99999):
        total=fsum(blocks[rng.randrange(starts)] for _ in range(m))
        if tail:
            total+=ends[rng.randrange(starts)]
        count+=total>=mean*n
    return (count+1)/100000


def split(rows,year,trials):
    """No acceptance decision. Includes documented zero fills, never drop missing labels."""
    if type(trials) is not int or trials<51 or year not in (2027,2028,2029):
        raise ValueError("invalid family or split")
    issuers=set()
    plans=set()
    dates=defaultdict(list)
    for r in rows:
        key=(r["issuer"],r["plan_id"])
        start,end=r["signal"],r["end"]
        if (not all(key) or key in plans or type(start) is not date or type(end) is not date
                or end<=start or start.year!=year or end.year!=year):
            raise ValueError("duplicate, wrong year or uncensored label")
        plans.add(key)
        issuers.add(key[0])
        scores=(r["base"],r["stress25"])
        if not all(type(x) in (int,float) and isfinite(x) for x in scores):
            raise ValueError("invalid event excess")
        if scores[1]>scores[0]:
            raise ValueError("inconsistent stress")
        dates[start].append(scores)
    if len(issuers)<30 or len(dates)<60:
        return {"status":"insufficient","dates":len(dates),"issuers":len(issuers)}
    base,stress=([fmean(x[k] for x in dates[d]) for d in sorted(dates)] for k in (0,1))
    p=probability(base)
    threshold=.05/(3*trials)
    return dict(dates=len(dates),issuers=len(issuers),base=fmean(base),stress25=fmean(stress),
                p=p,threshold=threshold,
                status="reject" if min(fmean(base),fmean(stress))<=0 or p>threshold else "needs_global_BH_and_contract")
