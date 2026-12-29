"""Frozen, synthetic-only simultaneous null challenge. No external observations or file arguments."""
import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import signal, stats

HERE=Path(__file__).resolve().parent
ALPHA=1/1380
TAIL=0.05/(2*1024)
LENGTHS=((80,56,56),(160,112,112))
SIZES=(32768,65536)
MODELS=('normal','student3','ar65','lag_scale','prefix80','common_intercept','negative_jump','positive_jump')
METHODS=('hac6','t_iid','sign','sym_e')
EVENTS=('zero_1','zero_2','zero_3','all_zero','only_zero_1','only_zero_2','only_zero_3','power')
SHIFTS=(0.,4.,.6)
BATCH=1024
Z=stats.norm.isf(ALPHA)


def frozen():
    pin='6300224c9eb7b927c374acc4fa4c9e84ac309168139ec941a58c2ff8046540e0'
    if hashlib.sha256((HERE/'preregistration.json').read_bytes()).hexdigest()!=pin:
        raise ValueError('protocol drift')
    return pin


def stream(stage,length,model):
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence([15062026,stage,length,model])))


def draw(rng,lengths,model,b=BATCH):
    total=sum(lengths)
    shape=(b,total)
    if model=='normal':
        x=rng.standard_normal(shape)
    elif model=='student3':
        x=rng.standard_t(3,shape)/np.sqrt(3.)
    elif model=='ar65':
        x=rng.standard_normal(shape)
        x[:,1:]*=np.sqrt(1-.65**2)
        x=signal.lfilter([1.],[1.,-.65],x,axis=1)
    elif model=='lag_scale':
        z=rng.standard_normal((b,total+1))
        x=z[:,1:]*np.where(z[:,:-1]<0,np.sqrt(1.9),np.sqrt(.1))
    elif model=='prefix80':
        common=rng.standard_normal((b,max(lengths)))
        return tuple(np.sqrt(.8)*common[:,:n]+np.sqrt(.2)*rng.standard_normal((b,n)) for n in lengths)
    elif model=='common_intercept':
        x=.5*rng.standard_normal((b,1))+np.sqrt(.75)*rng.standard_normal(shape)
    elif model in ('negative_jump','positive_jump'):
        x=np.where(rng.random(shape)<.98,.3,-14.7)+rng.uniform(-.001,.001,shape)
        if model=='positive_jump':
            x=-x
    else:
        raise ValueError('unknown law')
    return tuple(np.split(x,np.cumsum(lengths)[:-1],axis=1))


@lru_cache(None)
def critical(n):
    # sf(k-1) includes ties at the observed count k.
    k=next(i for i in range(n+2) if stats.binom.sf(i-1,n,.5)<ALPHA)
    return stats.t.isf(ALPHA,n-1),k


def decisions(x):
    """Rows=paths, columns=observations. Output [shift, method, path]."""
    b,n=x.shape
    if n<7 or not np.isfinite(x).all():
        raise ValueError('invalid synthetic data')
    s=x.sum(axis=1)
    u=x-s[:,None]/n
    squares=np.einsum('ij,ij->i',u,u)
    hac=squares.copy()
    for lag in range(1,7):
        hac+=2*(1-lag/7)*np.einsum('ij,ij->i',u[:,lag:],u[:,:-lag])
    if np.any(hac<=0) or np.any(squares<=0):
        raise ArithmeticError('undefined variance')
    tc,sign=critical(n)
    out=np.empty((3,4,b),dtype=bool)
    # Translation leaves the centered HAC and sample variance unchanged.
    for i,delta in enumerate(SHIFTS):
        shifted=s+n*delta
        out[i,0]=shifted>Z*np.sqrt(hac)
        out[i,1]=shifted>tc*np.sqrt(n*squares/(n-1))
        out[i,2]=np.count_nonzero(x>-delta,axis=1)>=sign
        out[i,3]=.5*shifted-.125*(squares+shifted**2/n)>np.log(1380.)
    return out


def combine(dec):
    null,strong,power=np.array(dec).transpose(1,0,2,3)
    rotations=[null[j]&strong[(j+1)%3]&strong[(j+2)%3] for j in range(3)]
    return np.stack([*null,null.all(axis=0),*rotations,power.all(axis=0)],axis=1)


@lru_cache(None)
def bounds(k,n):
    if not (type(k) is int and type(n) is int and 0<=k<=n and n>0):
        raise ValueError('binomial counts')
    lo=0. if k==0 else float(stats.beta.ppf(TAIL,k,n-k+1))
    hi=1. if k==n else float(stats.beta.isf(TAIL,k+1,n-k))
    if not (0<=lo<=k/n<=hi<=1):
        raise ArithmeticError('interval')
    return lo,hi


def summarize(k,n,event):
    lo,hi=bounds(k,n)
    state=('power' if event=='power' else 'counterexample' if lo>=ALPHA
           else 'below' if hi<ALPHA else 'unresolved')
    return dict(hits=k,n=n,rate=k/n,lower=lo,upper=hi,status=state)


def run(stage):
    pin=frozen()
    n=SIZES[stage]
    cells=[]
    for length,lens in enumerate(LENGTHS):
        for j,law in enumerate(MODELS):
            rng=stream(stage,length,j)
            counts=np.zeros((4,8),dtype=np.int64)
            for _ in range(n//BATCH):
                counts+=combine([decisions(x) for x in draw(rng,lens,law)]).sum(axis=2)
            for i,method in enumerate(METHODS):
                for k,event in enumerate(EVENTS):
                    cells.append(dict(length=length,law=law,method=method,event=event,
                                      **summarize(int(counts[i,k]),n,event)))
    return dict(stage=stage,protocol=pin,tail=TAIL,cells=cells)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--stage',required=True,choices=(0,1),type=int)
    print(json.dumps(run(p.parse_args().stage),sort_keys=True,separators=(',',':')))
