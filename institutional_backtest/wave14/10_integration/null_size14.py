"""Synthetic iid Gaussian reference. Never changes the locked primary test."""
import json
from math import erfc, sqrt
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate14 import HOME, pinned, budget

PIN="c091c5c75b1b63e57ba7cf7dd8d7f606177e03adfd56360c76141f69b59db200"


def score(x):
    means=x.mean(axis=1)
    centered=x-means[:,None]
    q=(centered**2).sum(axis=1)
    for lag in range(1,7):
        q += 2*(1-lag/7)*(centered[:,lag:]*centered[:,:-lag]).sum(axis=1)
    if (q<=0).any():
        raise ValueError("degenerate")
    return means*sqrt(x.shape[1]), means*x.shape[1]/np.sqrt(q)


def lower_bound(n,z):
    # For iid normal inputs, the mean is independent of all centered residuals.
    # E[e_i e_j] = 1{i=j} - 1/n. Apply Jensen to Phi(-z*sqrt(v)) on v>0.
    ev=1-1/n-2*sum((1-lag/7)*(1-lag/n) for lag in range(1,7))/n
    return .5*erfc(z*sqrt(ev)/sqrt(2))


def simulate():
    pinned(HOME/"calibration_lock.json",PIN)
    z=budget()["z"]
    rng=np.random.Generator(np.random.PCG64(140069))
    counts=np.zeros((2,4),dtype=np.int64)
    for _ in range(512):
        x=rng.standard_normal((256,192))
        exceed=np.stack([score(block) for block in np.split(x,[80,136],axis=1)],axis=-1)>z
        counts[:,:3]+=exceed.sum(axis=1)
        counts[:,3]+=exceed.all(axis=2).sum(axis=1)
    return dict(scope="synthetic independent Gaussian null only", rows=131072,
                columns=["development","validation","historical_veto","all_three"],
                nominal=.05/69, known_variance_counts=counts[0].tolist(),
                hac_counts=counts[1].tolist(),
                jensen_bound=[round(lower_bound(n,z),10) for n in (80,56,56)],
                actual_returns_opened=False, threshold_changed=False)


if __name__=="__main__":
    print(json.dumps(simulate(),indent=2))
