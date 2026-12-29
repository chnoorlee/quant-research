"""Sharp synthetic variance bounds. No fitting or data arguments."""
from fractions import Fraction as F
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from director16 import require, result


def variances(sizes, shared):
    n=sum(sizes)
    g=len(sizes)
    a=sum(F(m if m not in shared else m*m,g*g*m*m) for m in sizes)
    b=sum(F(m if m not in shared else m*m,n*n) for m in sizes)
    return a,b


def bounds(sizes):
    require(sizes and all(type(m) is int and m>0 for m in sizes))
    levels=sorted(set(sizes)-{1})
    candidates=[]
    for i in range(len(levels)+1):
        for shared in (levels[i:],levels[:i]):
            a,b=variances(sizes,shared)
            candidates.append((a/b,F(9,10)*b-a,tuple(shared)))
    gain=max(v[1] for v in candidates)
    return min(candidates)[0],max(candidates)[0],gain/(F(1,10)+gain) if gain>=0 else None


def report():
    d=result()
    lo,hi,cap=bounds(list(map(len,d["components"])))
    return dict(scope="synthetic_covariance_only", graph=d["graph_sha256"],
                lower=str(lo),upper=str(hi),common_market_cap=str(cap),
                decimal=[float(x) for x in (lo,hi,cap)],real_returns_read=False)


if __name__=="__main__":
    print(json.dumps(report(),indent=2))
