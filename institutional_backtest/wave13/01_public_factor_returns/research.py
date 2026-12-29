"""Frozen monthly overlay experiment. Author archive inputs stay in memory."""
import json
from pathlib import Path
from math import erfc, sqrt
import numpy as np
from french import acquire

ROOT=Path(__file__).resolve().parent
SEGMENTS=('development','validation','historical_veto')
BUDGET=json.loads((ROOT/'budget.json').read_text())


def weights(x):
    if x.ndim!=2 or x.shape[1]!=4 or len(x)<=37 or not np.isfinite(x).all():
        raise ValueError('panel')
    sigma=np.array([x[t-37:t-1].std(axis=0,ddof=1) for t in range(37,len(x))])
    if (sigma<=0).any():
        raise ValueError('constant spread')
    raw=1/sigma
    return raw/raw.sum(axis=1,keepdims=True)


def overlay(x,w,bps):
    # Reset long-short notionals. Charge both opening and closing at boundaries.
    turnover=np.abs(np.diff(w,axis=0,prepend=np.zeros((1,4)))).sum(axis=1)
    turnover[-1]+=np.abs(w[-1]).sum()
    net=(x[37:]*w).sum(axis=1)-turnover*bps/10000-.01/12
    if np.min(net)<=-1:
        raise ValueError('insolvency')
    return net,turnover


def sharpe(x):
    return x.mean(axis=-1)*sqrt(12)/x.std(axis=-1,ddof=1)


def stats(x,traded):
    wealth=np.r_[1.,np.cumprod(1+x)]
    return dict(mean_ann=float(x.mean()*12),vol_ann=float(x.std(ddof=1)*sqrt(12)),
                max_drawdown=float((1-wealth/np.maximum.accumulate(wealth)).max()),
                sharpe=float(sharpe(x)),annual_L1=float(traded.mean()*12))


def hac(y,b,m):
    design=np.column_stack([np.ones(len(y)),b,m])
    if np.linalg.matrix_rank(design)!=3:
        raise ValueError('rank')
    inverse=np.linalg.inv(design.T@design)
    coef=inverse@design.T@y
    influence=(design@inverse[:,0])*(y-design@coef)
    var=influence@influence
    for j in range(1,7):
        var+=2*(1-j/7)*(influence[j:]@influence[:-j])
    if not var>0:
        raise ValueError('degenerate HAC')
    t=coef[0]/sqrt(var)
    return dict(intercept_ann=float(coef[0]*12),t=float(t),one_sided_p=.5*erfc(t/sqrt(2)))


def bootstrap(y,b,seed):
    n=len(y)
    starts=np.random.default_rng(seed).integers(n,size=(2000,(n+11)//12))
    ids=((starts[:,:,None]+np.arange(12))%n).reshape(2000,-1)[:,:n]
    return np.quantile(sharpe(y[ids])-sharpe(b[ids]),[.025,.975]).tolist()


def segment(data,seed):
    x=data[:,1:]
    w=weights(x)
    costs={}
    for bp in (0,10,25,50):
        y,ty=overlay(x,w,bp)
        b,tb=overlay(x,np.full_like(w,.25),bp)
        costs[str(bp)]={'candidate':stats(y,ty),'equal':stats(b,tb)}
        if bp==10:
            main=(y,b)
    y,b=main
    a,c=costs['10'].values()
    test=hac(y,b,data[37:,0])
    gates={'sharpe':a['sharpe']>=.50,'improvement':a['sharpe']-c['sharpe']>=.10,
           'risk':a['vol_ann']<=.95*c['vol_ann'],'mean':a['mean_ann']>c['mean_ann'],
           'drawdown':a['max_drawdown']<=.25,'stress':costs['25']['candidate']['sharpe']>=0,
           'alpha':test['one_sided_p']<.05/BUDGET['global_denominator_floor']}
    return dict(n=len(y),costs=costs,hac=test,ci95=bootstrap(y,b,seed),
                vetoes=[k for k,v in gates.items() if not v]),np.stack(main)


def period(panel,end):
    dates,arr=panel
    blocks=[]
    results={}
    for i,(lo,hi) in enumerate([(196401,199312),(199401,200812),(200901,end)]):
        mask=(dates>=lo)&(dates<=hi)
        if mask.sum()!=12*(hi//100-lo//100+1):
            raise ValueError('incomplete split')
        result,block=segment(arr[mask],1301+i)
        results[SEGMENTS[i]]=result
        blocks.append(block)
    y,b=np.concatenate(blocks,axis=1)
    p=max(item['hac']['one_sided_p'] for item in results.values())
    return dict(segments=results,pooled_delta=float(sharpe(y)-sharpe(b)),raw_p=p,
                bonferroni=min(1.,p*BUDGET['global_denominator_floor']),
                bh_padded=min(1.,p*BUDGET['BH_pad_to']),
                passed=all(not r['vetoes'] for r in results.values()))


def run():
    inputs=json.loads((ROOT/'availability.json').read_text())
    log=[]
    panels={}
    for row in inputs:
        y=row['year']
        panel=acquire(y,log)
        if panel is None or row['sha256']!=log[-1]['sha256']:
            return dict(status='data_blocked',log=log)
        panels[y]=panel
    main=period(panels[2025],202412)
    old,new=[period(panels[y],202312) for y in (2024,2025)]
    delta=abs(new['pooled_delta']-old['pooled_delta'])
    stable=delta<.05 and old['passed']==new['passed']
    return dict(status='historical_only' if stable and main['passed'] else 'rejected',
                primary=main,version_audit=dict(old_delta=old['pooled_delta'],
                new_delta=new['pooled_delta'],difference=delta,old_pass=old['passed'],
                new_pass=new['passed'],stable=stable),alpha_found=False,prospective_days=0)


if __name__=='__main__':
    try:
        output=json.dumps(run(),indent=2,allow_nan=False)
    except Exception:
        raise SystemExit('Aborted: input or computation failure') from None
    print(output)
