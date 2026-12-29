"""Only generated standard normal draws. No file inputs, no strategy or calibration search."""
from math import sqrt
from statistics import NormalDist
import json

LIMIT=NormalDist().inv_cdf(1-1/1380)


def statistic(x):
    import numpy as np
    n=x.shape[1]
    avg=x.mean(axis=1)
    u=x-avg[:,None]
    s=(u*u).sum(axis=1)
    for k in range(1,7):
        s+=2*(1-k/7)*(u[:,k:]*u[:,:-k]).sum(axis=1)
    if not (np.isfinite(s)&(s>0)).all():
        raise ValueError('undefined long run variance')
    return avg*n/np.sqrt(s)


def wilson(hits,n):
    p=hits/n
    z=NormalDist().inv_cdf(.975)
    scale=1+z*z/n
    center=(p+z*z/(2*n))/scale
    radius=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/scale
    return [round(center-radius,7),round(center+radius,7)]


def simulate(n):
    import numpy as np
    rng=np.random.Generator(np.random.PCG64(1406))
    hits=0
    for _ in range(100):
        hits+=int((statistic(rng.standard_normal((1000,n)))>LIMIT).sum())
    return dict(n=n,hits=hits,draws=100000,rate=hits/100000,wilson95=wilson(hits,100000),
                ratio_to_nominal=round(hits*1380/100000,4))


def report():
    return dict(synthetic_only=True,one_sided_nominal='1/1380',strict_z=round(LIMIT,9),
                min_plus_one_draws=1380,simulations=[simulate(n) for n in (80,56)])


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
