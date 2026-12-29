"""Deterministic cosine fixture; no files read, no market inputs."""
import json
import sys
import numpy as np
from group16 import fictional_plan,evaluate,structure,MONTHS


def artificial(plan,rho):
    # Orthogonal nonconstant DCT-II columns with unit sample variance.
    n=len(MONTHS)
    k=len(plan.ids)
    grid=(np.arange(n)+.5)[:,None]*np.arange(1,k+len(plan.groups)+1)
    basis=np.sqrt(2*(n-1)/n)*np.cos(np.pi*grid/n)
    membership={j:i for i,g in enumerate(plan.groups) for j in g}
    common=basis[:,[k+membership[j] for j in plan.ids]]
    return .01*(np.sqrt(1-rho)*basis[:,:k]+np.sqrt(rho)*common)


def check():
    p=fictional_plan()
    s=structure(p)
    rows=[]
    for rho in (0.,s['toy_break_even_correlation'],1.):
        x=artificial(p,rho)
        result=evaluate(x,p,columns=p.ids,months=MONTHS,unit='decimal_simple',expected_digest=p.digest)
        var=lambda arm:(1-rho)*s['column_hhi_'+arm]+rho*s['group_hhi_'+arm]
        predicted=var('grouped')/var('base')
        observed=result['windows']['full']['gross_ratio']
        if abs(observed-predicted)>1e-12:
            raise ArithmeticError('covariance identity')
        rows.append(dict(rho=rho,predicted_ratio=predicted,synthetic=result))
    return dict(fictional_only=True,market_evidence=False,structure=s,cases=rows)


if __name__=='__main__':
    if len(sys.argv)!=1:
        raise SystemExit('No inputs accepted')
    print(json.dumps(check(),indent=2,allow_nan=False))
