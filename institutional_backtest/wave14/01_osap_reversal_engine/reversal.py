"""Wave14 arithmetic kernel. No input file reader, network, or execution adapter."""
from decimal import Decimal, localcontext
from math import erfc, sqrt, isfinite
from statistics import NormalDist
import numpy as np

CANDIDATE = 'W14_OSAP_REVERSAL_3_SKIP_1'
SPLITS = (('development', 2009, 2015, 80), ('validation', 2016, 2020, 56),
          ('historical_veto', 2021, 2025, 56))
MONTHS = tuple(y*100+m for y in range(2009,2026) for m in range(1,13))
COSTS = (0,10,25,50)


class Blocked(ValueError):
    """Data or design problem. Never substitute a p value for an unavailable test."""


def require(ok, reason):
    if not ok:
        raise Blocked(reason)


def preflight(pool, columns, months, unit, reserved, actual, root_floor=69):
    """Structural checks only. The director must attest eligibility upstream."""
    for n in (reserved,actual,root_floor):
        require(type(n) is int and n>0,'invalid family')
    require(reserved==actual==1,'director budget halt')
    batch=max(reserved,actual)
    family=max(root_floor,68+batch)
    require(type(pool) is tuple and len(pool)>=20,'minimum pool')
    require(all(type(k) is str and k.isascii() and k.isprintable()
                and k.strip()==k and k for k in pool),'invalid ID')
    require(len(set(pool))==len(pool) and tuple(sorted(pool))==pool,'unique sorted IDs')
    require(tuple(columns)==pool,'pool drift')
    require(all(type(m) is int for m in months) and tuple(months)==MONTHS,'calendar')
    require(unit in ('decimal','percent'),'unit')
    critical=NormalDist().inv_cdf(1-.05/family)
    return dict(batch=batch,family=family,raw_p_strictly_below=.05/family,
                one_sided_z=critical,minimum_cells=len(pool)*len(MONTHS),
                segments={label:dict(n=n,lag6_pairs=n-6,
                    iid_effect_at_80pct_power=(critical+NormalDist().inv_cdf(.80))/sqrt(n))
                    for label,_,_,n in SPLITS})


def targets(x):
    """Columns must be pre-sorted ASCII. Decimal addition avoids binary tie noise."""
    n,k=x.shape
    require(n>4 and k>=20,'shape')
    size=k//5
    w=np.zeros((n-4,k))
    with localcontext() as ctx:
        ctx.prec=80
        for t in range(4,n):
            score=[sum(Decimal(str(v)) for v in col) for col in x[t-4:t-1].T]
            chosen=sorted(range(k),key=score.__getitem__)[:size]
            w[t-4,chosen]=1/size
    return w


def settle(realized,w,bp):
    require(bp in COSTS and realized.shape==w.shape and len(w)>0,'settlement')
    require(np.isfinite(w).all() and np.all(w>=0) and
            np.allclose(w.sum(axis=1),1,rtol=0,atol=1e-12),'notional')
    traded=np.abs(np.diff(w,axis=0,prepend=np.zeros_like(w[:1]))).sum(axis=1)
    traded[-1]+=np.abs(w[-1]).sum()
    r=(realized*w).sum(axis=1)-traded*(bp/10000)-.01/12
    require(np.isfinite(r).all() and np.all(r>-1),'invalid net path')
    return r,traded


def hac6(delta):
    x=np.asarray(delta,dtype=float)
    require(x.ndim==1 and len(x)>7 and np.isfinite(x).all(),'HAC shape')
    n=len(x)
    centered=x-x.mean()
    meat=centered@centered
    for lag in range(1,7):
        meat+=2*(1-lag/7)*(centered[lag:]@centered[:-lag])
    require(np.ptp(x)>0 and isfinite(meat) and meat>0,'degenerate HAC')
    se=sqrt(meat)/n
    z=float(x.mean()/se)
    require(isfinite(z),'invalid z')
    return dict(mean_monthly=float(x.mean()),se=se,z=z,p=.5*erfc(z/sqrt(2)))


def stats(r,traded):
    sd=float(r.std(ddof=1))
    require(np.ptp(r)>0 and isfinite(sd) and sd>0,'constant path')
    logwealth=np.r_[0.,np.cumsum(np.log1p(r))]
    dd=-np.expm1(logwealth-np.maximum.accumulate(logwealth))
    return dict(sharpe=float(sqrt(12)*r.mean()/sd),max_drawdown=float(dd.max()),
                mean_ann=float(12*r.mean()),mean_monthly_L1=float(traded.mean()))


def segment(raw,unit):
    w=targets(raw)
    x=raw.astype(float)/(100 if unit=='percent' else 1)
    equal=np.full_like(w,1/x.shape[1])
    costs={}
    veto=[]
    for bp in COSTS:
        y,ty=settle(x[4:],w,bp)
        b,tb=settle(x[4:],equal,bp)
        a=stats(y,ty)
        excess=float((y-b).mean())
        costs[str(bp)]=dict(candidate=a,equal=stats(b,tb),mean_monthly_difference=excess)
        if bp==10:
            test=hac6(y-b)
        if bp in (10,25):
            for name,ok in [('spread',excess>0),('sharpe',a['sharpe']>=(.5 if bp==10 else 0)),
                            ('drawdown',a['max_drawdown']<=.25)]:
                if not ok:
                    veto.append(f'{bp}_{name}')
    return dict(n=len(w),costs=costs,hac=test,economic_veto=veto)


def adjustments(p,peers,batch,family):
    """Exact BH for this candidate. Missing peer slots padded with 1 only here."""
    require(len(peers)<batch and family>=68+batch,'family overflow')
    vals=[p]+[1. if v is None else v for v in peers]
    require(all(type(v) in (float,int) and isfinite(v) and 0<=v<=1 for v in vals),'p value')
    vals=sorted(vals+[1.]*(batch-len(vals)))
    q=min(v*batch/i for i,v in enumerate(vals,1) if v>=p)
    bonf=min(1.,p*family)
    strict_bh=any(v<.05*i/batch for i,v in enumerate(vals,1) if v>=p)
    return dict(bh=q,bonferroni=bonf,
                strict_pass=strict_bh and q<.05 and p<.05/family and bonf<.05)


def compute(panel,*,pool,columns,months,unit,reserved,actual,root_floor=69,peers=()):
    """In-memory arithmetic only. Never use as authority to open a data source."""
    plan=preflight(pool,columns,months,unit,reserved,actual,root_floor)
    require(isinstance(panel,np.ndarray) and not np.ma.isMaskedArray(panel)
            and panel.dtype.kind in 'fiu' and panel.shape==(len(MONTHS),len(pool)),
            'panel shape or type')
    require(np.isfinite(panel).all(),'nonfinite or missing')
    require(len(peers)==0,'director budget halt')
    splits={}
    offset=0
    for label,lo,hi,n in SPLITS:
        length=12*(hi-lo+1)
        require(length==n+4,'split mismatch')
        splits[label]=segment(panel[offset:offset+length],unit)
        offset+=length
    require(offset==len(MONTHS),'calendar partition')
    p=max(item['hac']['p'] for item in splits.values())
    adj=adjustments(p,peers,plan['batch'],plan['family'])
    return dict(candidate_id=CANDIDATE,structure=plan,splits=splits,raw_p=p,
                adjustments=adj,arithmetic_pass=adj['strict_pass'] and
                all(not v['economic_veto'] for v in splits.values()),
                alpha_found=False,capital_authorized=False,verified_days=0)
