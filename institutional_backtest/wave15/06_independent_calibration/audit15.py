"""Deterministic controls, counterexamples and all-family audit. No data reader except fixed simulations."""
from collections import Counter
from itertools import product
from math import ceil, floor, log, log2, log1p, sqrt
import hashlib
import json
import numpy as np
from scipy import integrate, stats
import challenge15 as c


def controls(n):
    distance=np.abs(np.arange(n)[:,None]-np.arange(n))
    kernel=np.maximum(0,1-distance/7)
    projection=np.eye(n)-np.ones((n,n))/n
    a=projection@kernel@projection/n
    eigen=np.maximum(np.linalg.eigvalsh(a),0.)
    def integrand(theta):
        return np.exp(-.5*np.log1p(eigen*c.Z**2/np.sin(theta)**2).sum())/np.pi
    hac,err=integrate.quad(integrand,0,np.pi/2,epsabs=1e-13)
    sign=c.critical(n)[1]
    rho=.65
    ar=rho**distance
    size=n*n/ar.sum()
    return dict(n=n,expected_iid_hac=round(float(np.trace(a)),9),
                iid_hac_size=round(hac,10),integration_error_estimate=round(err,15),
                iid_t_size=c.ALPHA,minimum_sign_count=sign,
                iid_sign_size=round(float(stats.binom.sf(sign-1,n,.5)),10),
                independent_full_blocks_7=n//7,min_block_flip_p=2**(-(n//7)),
                ar65_effective_n=round(float(size),6),
                ar65_expected_hac_over_target=round(float(np.sum(a*ar)*size/n),6),
                common_intercept_effective_n=round(n/(1+.25*(n-1)),6),
                rare_no_jump_lower=.98**n,
                max_uniformly_valid_power_against_positive_component=min(1.,c.ALPHA/.98**n))


def validate(d,s):
    if d['protocol']!=c.frozen() or d['stage']!=s or d['tail']!=c.TAIL:
        raise ValueError('protocol mismatch')
    index={}
    for r in d['cells']:
        k=tuple(r[name] for name in ('length','law','method','event'))
        if k in index:
            raise ValueError('duplicate cell')
        index[k]=r
    if set(index)!=set(product(range(2),c.MODELS,c.METHODS,c.EVENTS)):
        raise ValueError('family incomplete')
    for (length,law,method,event),row in index.items():
        expected=c.summarize(row['hits'],c.SIZES[s],event)
        if any(row[k]!=v for k,v in expected.items()):
            raise ValueError('decision drift')
        if event=='power':
            continue
        if event=='all_zero' and any(row['hits']>index[length,law,method,f'zero_{j}']['hits'] for j in (1,2,3)):
            raise ValueError('inconsistent conjunction')
        if event.startswith('only_zero_') and row['hits']>index[length,law,method,event[5:]]['hits']:
            raise ValueError('inconsistent rotation')
    return index


def read_stage(raw,s):
    pins=('562c25edad6ac681e3c727c9ba1b548dbd2a7cd57c914dad4179ba73f8b5d26b',
          'da047fdfe52099aea0133e64123ce3da91cd701f2a2ed7ca1bc0adec6dd2873e')
    if hashlib.sha256(raw).hexdigest()!=pins[s]:
        raise ValueError('simulation drift')
    return json.loads(raw)


def report():
    analytical={n:controls(n) for n in (56,80,112,160)}
    stages=[]
    for s in (0,1):
        data=read_stage((c.HERE/f'stage{s}.json').read_bytes(),s)
        idx=validate(data,s)
        checks=[]
        for length,j,method in product(range(2),range(3),c.METHODS[:3]):
            n=c.LENGTHS[length][j]
            row=idx[length,'normal',method,'zero_'+str(j+1)]
            ref=analytical[n][dict(hac6='iid_hac_size',t_iid='iid_t_size',sign='iid_sign_size')[method]]
            checks.append(row['lower']<=ref<=row['upper'])
        if not all(checks):
            raise ValueError("iid control failure")
        stages.append(dict(stage=s,iid_reference_checks=len(checks),covered=sum(checks),
                          null_counts={m:dict(Counter(r['status'] for r in data['cells']
                            if r['method']==m and r['event']!='power')) for m in c.METHODS}))
    return dict(synthetic_only=True,prior_trials=61,denominator=69,new_trials=0,
                threshold='strict 1/1380',error_budget_per_tail='1/40960',
                stages=stages,analytical=analytical,
                zero_hits_min_paths=floor(log(c.TAIL)/log1p(-c.ALPHA))+1,
                min_independent_signs=floor(log2(1380))+1,min_plus_one_draws=1380,
                rare_short_all_zero_lower=.98**192,
                positive_component_min_n_for_80pct=ceil(log(c.ALPHA/.8)/log(.98)),
                methods_meeting_every_bound=[m for m in c.METHODS if all(
                    d['null_counts'][m].get('below',0)==112 for d in stages)],
                verified_days=0,capital=0,alpha_found=False)


if __name__=='__main__':
    print(json.dumps(report(),indent=2,sort_keys=True))
