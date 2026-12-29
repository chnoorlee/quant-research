"""No files or external data as inputs. Reproduce the frozen synthetic experiment."""
from functools import lru_cache
from math import comb, sqrt, log, floor, prod, pi
import json
import sys
import numpy as np
from scipy import stats, integrate
from scipy.signal import lfilter

SEEDS=(150169,150269)
WINDOWS=((80,56,56),(320,224,224))
MODELS=('normal','t3','garch','ar50','cross70','skew')
METHODS=('hac6','student','sign4','cantelli')
ENDPOINTS=('single1','single2','single3','all_zero','null1','null2','null3','power25','power50')
SHIFTS=np.array([0.,20.,.25,.50])
N=65536
BATCH=1024
ALPHA=1/1380
FAMILY=len(SEEDS)*len(WINDOWS)*len(MODELS)*len(METHODS)*len(ENDPOINTS)
TAIL=.025/FAMILY
Z=stats.norm.isf(ALPHA)


@lru_cache(None)
def sign_cut(blocks):
    # Include the observed sign configuration. Strict inequality via exact integers.
    mass=0
    for k in range(blocks,-1,-1):
        mass+=comb(blocks,k)
        if mass*1380>=2**blocks:
            return k+1
    raise AssertionError()


@lru_cache(None)
def thresholds(n):
    return float(stats.t.isf(ALPHA,n-1)),sqrt(3*(2/ALPHA-1)/n)


def generate(rng,model,lengths,b):
    n=sum(lengths)
    if model=='normal':
        x=rng.standard_normal((b,n))
    elif model=='t3':
        x=rng.standard_t(3,(b,n))/sqrt(3)
    elif model=='skew':
        x=1-rng.exponential(size=(b,n))
    elif model=='cross70':
        common=rng.standard_normal((b,max(lengths)))
        return [sqrt(.7)*common[:,:m]+sqrt(.3)*rng.standard_normal((b,m)) for m in lengths]
    elif model=='ar50':
        z=rng.standard_normal((b,n))
        z[:,1:]*=sqrt(.75)
        x=lfilter([1.],[1.,-.5],z,axis=1)
    elif model=='garch':
        x=rng.standard_normal((n+256,b))
        h=np.ones(b)
        for row in x:
            row*=np.sqrt(h)
            h=.05+.10*row*row+.85*h
        x=x[256:].T.copy()
    else:
        raise ValueError('unknown model')
    return np.split(x,np.cumsum(lengths[:-1]),axis=1)


def cutoffs(x):
    """Minimum shift for rejection except sign, which needs inclusive count."""
    b,n=x.shape
    if n%4 or n<=6 or not np.isfinite(x).all():
        raise ValueError('invalid panel')
    tcrit,cantelli=thresholds(n)
    means=x.mean(axis=1)
    u=x-means[:,None]
    ss=np.einsum('ij,ij->i',u,u)
    meat=ss.copy()
    for j in range(1,7):
        meat+=2*(1-j/7)*np.einsum('ij,ij->i',u[:,:-j],u[:,j:])
    if np.any(meat<=0) or np.any(ss<=0):
        raise ValueError('degenerate variance')
    return np.stack((Z*np.sqrt(meat)/n-means,
                     tcrit*np.sqrt(ss/(n*(n-1)))-means,
                     np.full(b,cantelli)-means))


def reject(x):
    # Constant location shifts leave all centered residuals unchanged.
    critical=cutoffs(x)
    b,n=x.shape
    blocks=x.reshape(b,n//4,4).sum(axis=2)
    hits=np.empty((4,4,b),dtype=bool)
    hits[[0,1,3]]=critical[:,None,:]<SHIFTS[None,:,None]
    for j,d in enumerate(SHIFTS):
        hits[2,j]=(blocks > -4*d).sum(axis=1)>=sign_cut(n//4)
    return hits


def count(parts):
    # dimensions (segment, method, shift, replication)
    r=np.stack([reject(x) for x in parts])
    z=r[:,:,0]
    outcomes=[*z,z.all(axis=0)]
    for i in range(3):
        outcomes.append(z[i]&r[(i+1)%3,:,1]&r[(i+2)%3,:,1])
    outcomes.extend([r[:,:,j].all(axis=0) for j in (2,3)])
    return np.stack(outcomes,axis=1).sum(axis=-1)


@lru_cache(None)
def interval(k):
    if not 0<=k<=N:
        raise ValueError('count')
    return dict(hits=k,rate=k/N,
                lo=0. if k==0 else float(stats.beta.ppf(TAIL,k,N-k+1)),
                hi=1. if k==N else float(stats.beta.isf(TAIL,k+1,N-k)))


def simulate(seed,wi,mi):
    rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed,wi,mi])))
    lengths=WINDOWS[wi]
    totals=np.zeros((len(METHODS),len(ENDPOINTS)),dtype=np.int64)
    for _ in range(N//BATCH):
        totals+=count(generate(rng,MODELS[mi],lengths,BATCH))
    return {m:{label:interval(int(k)) for label,k in zip(ENDPOINTS,row)}
            for m,row in zip(METHODS,totals)}


@lru_cache(None)
def gaussian(n):
    j=np.arange(n)
    K=np.maximum(0.,1-abs(j[:,None]-j)/7)
    P=np.eye(n)-np.ones((n,n))/n
    eigen=np.linalg.eigvalsh(P@K@P/n)
    if eigen.min() < -1e-12:
        raise ValueError('kernel')
    eig=eigen[eigen>1e-14]

    def integrand(theta):
        return np.exp(-.5*np.log1p(eig*(Z/np.sin(theta))**2).sum())/pi

    prob,error=integrate.quad(integrand,0,pi/2,epsabs=1e-14,epsrel=1e-12)
    blocks=n//4
    k=sign_cut(blocks)
    tcrit,c=thresholds(n)
    out=dict(blocks=blocks,minimum_sign_p=2.**(-blocks),positive_required=k,
             hac6=prob,quadrature_error_estimate=error,cantelli_mean_cutoff=c)
    for shift,key in ((0.,'size'),(.25,'power25'),(.5,'power50')):
        # Linear tail underflows in double precision. Preserve the log probability.
        out[key+'_cantelli_log10']=float(stats.norm.logsf((c-shift)*sqrt(n))/log(10))
        out[key]=dict(student=float(stats.nct.sf(tcrit,n-1,shift*sqrt(n))),
                      sign4=float(stats.binom.sf(k-1,blocks,stats.norm.cdf(2*shift))),
                      cantelli=float(stats.norm.sf((c-shift)*sqrt(n))))
    out['size']['hac6']=prob
    return out


def summarize(cells,lengths):
    g={n:gaussian(n) for n in set(lengths)}
    verdict={}
    for m in METHODS:
        rows=[(key,c[m]) for key,c in cells.items()]
        upper,at=max((r[e]['hi'],key+'/'+e) for key,r in rows for e in ENDPOINTS[:7])
        lower=min(r['power50']['lo'] for _,r in rows)
        breaches=sum(r[e]['lo']>=ALPHA for _,r in rows for e in ENDPOINTS[:7])
        unresolved=sum(r[e]['lo']<ALPHA<=r[e]['hi'] for _,r in rows for e in ENDPOINTS[:7])
        verdict[m]=dict(max_null_upper=upper,worst_cell=at,breaches=breaches,
                        unresolved=unresolved,min_power50_lower=lower,
                        passes=upper<ALPHA and lower>=.8)
    log_power={key:sum(g[n][key+'_cantelli_log10'] for n in lengths)
               for key in ('power25','power50')}
    controls=[]
    for seed in SEEDS:
        for i,n in enumerate(lengths):
            for m in METHODS:
                ci=cells[f'{seed}/normal'][m][ENDPOINTS[i]]
                if not ci['lo']<=g[n]['size'][m]<=ci['hi']:
                    controls.append([seed,i,m])
    return dict(lengths=lengths,verdict=verdict,gaussian=g,
                gaussian_joint_power={key:{m:prod(g[n][key][m] for n in lengths)
                    for m in METHODS[1:]} for key in ('power25','power50')},
                gaussian_control_misses=controls,cantelli_joint_log10=log_power)


def run():
    if FAMILY!=864 or N%BATCH:
        raise ValueError('design changed')
    out=dict(family=FAMILY,tail=TAIL,alpha=ALPHA,reps=N,
             minimum_zero_hit_reps=floor(log(TAIL)/np.log1p(-ALPHA))+1,
             minimum_sign_blocks=(1380).bit_length(),experiments=[])
    for wi,lengths in enumerate(WINDOWS):
        cells={}
        for seed in SEEDS:
            for mi,model in enumerate(MODELS):
                cells[f'{seed}/{model}']=simulate(seed,wi,mi)
                print(wi,seed,model,file=sys.stderr,flush=True)
        out['experiments'].append(dict(summary=summarize(cells,lengths),cells=cells))
    return out


if __name__=='__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
