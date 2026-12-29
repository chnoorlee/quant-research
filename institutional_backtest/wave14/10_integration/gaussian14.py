"""Post-simulation analytic check. No candidate or data input, no threshold choice."""
import json
from math import pi, fsum
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate14 import budget, require


def spectrum(n):
    # Eigenvalues of the centered Bartlett kernel, omitting the constant direction.
    idx=np.arange(n)
    weights=np.maximum(0,1-np.abs(idx[:,None]-idx[None,:])/7)
    centered=weights-weights.mean(axis=1)[:,None]-weights.mean(axis=0)[None,:]+weights.mean()
    values=np.linalg.eigvalsh(centered)/n
    require(abs(values[0])<1e-12 and values[1]>0,"rank")
    return values[1:]


def bracket(n, intervals=32768):
    # Craig's identity followed by the Laplace transform of a Gaussian quadratic.
    # f(theta) is increasing from zero. Left/right sums enclose the integral
    # in exact arithmetic. Floating-point eigensolution is not interval arithmetic.
    v=spectrum(n)
    z=budget()["z"]
    step=pi/(2*intervals)
    def integrand(k):
        angle=step*k
        return np.exp(-.5*np.log1p(v[None,:]*(z/np.sin(angle[:,None]))**2).sum(axis=1))
    sums=[]
    for lo in range(1,intervals,512):
        sums.append(fsum(integrand(np.arange(lo,min(lo+512,intervals)))))
    lower=fsum(sums)/(2*intervals)
    upper=lower+integrand(np.array([intervals]))[0]/(2*intervals)
    return dict(n=n, left=round(lower,12), right=round(float(upper),12),
                midpoint_ratio=round((lower+upper)*690,4))


def audit():
    return dict(scope="post-simulation independent standard normal null only",
                interpretation="single split size, not joint all-null risk or observed performance",
                changed_rule=False, brackets=[bracket(n) for n in (80,56)])


if __name__=="__main__":
    print(json.dumps(audit(),indent=2))
