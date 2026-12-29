"""Fixed graph arithmetic only. No return reader or approval interface."""
from dataclasses import dataclass
from fractions import Fraction as F
from hashlib import sha256
import json
import numpy as np


class Stop(ValueError):
    """Unidentifiable comparison or malformed evidence."""


def require(ok, reason):
    if not ok:
        raise Stop(reason)


def fingerprint(value):
    return sha256(json.dumps(value,ensure_ascii=True,sort_keys=True,
                             separators=(',',':')).encode('ascii')).hexdigest()


def valid_id(k):
    return type(k) is str and k and k==k.strip() and k.isascii() and k.isprintable()


def components(ids,edges):
    """Connected components of a previously reviewed undirected graph, no relabeling."""
    require(type(ids) is tuple and ids and all(map(valid_id,ids)),'IDs')
    require(tuple(sorted(set(ids)))==ids,'unsorted or duplicate IDs')
    require(len(set(k.casefold() for k in ids))==len(ids),'case collision')
    graph={k:set() for k in ids}
    for a,b in edges:
        require(a in graph and b in graph and a!=b,'edge endpoints')
        require(b not in graph[a],'duplicate undirected edge')
        graph[a].add(b)
        graph[b].add(a)
    remaining=set(ids)
    groups=[]
    for k in ids:
        if k not in remaining:
            continue
        todo=[k]
        group=set()
        while todo:
            node=todo.pop()
            if node in remaining:
                remaining.remove(node)
                group.add(node)
                todo.extend(graph[node])
        groups.append(tuple(sorted(group)))
    return tuple(groups)


@dataclass(frozen=True)
class Plan:
    ids: tuple
    groups: tuple
    base: tuple
    grouped: tuple

    @property
    def digest(self):
        return fingerprint([self.ids,self.groups,[str(x) for x in self.base],
                            [str(x) for x in self.grouped]])


def make_plan(ids,edges):
    groups=components(ids,edges)
    n,g=len(ids),len(groups)
    sizes={k:len(group) for group in groups for k in group}
    return Plan(ids,groups,(F(1,n),)*n,tuple(F(1,g*sizes[k]) for k in ids))


def hhi(w):
    return sum(v*v for v in w)


def structure(plan):
    n,g=len(plan.ids),len(plan.groups)
    sizes=[len(group) for group in plan.groups]
    mass=tuple(F(s,n) for s in sizes)
    base_group=hhi(mass)
    group_gain=base_group-F(1,g)
    column_penalty=hhi(plan.grouped)-F(1,n)
    l1=sum(abs(x-y) for x,y in zip(plan.base,plan.grouped))
    threshold=column_penalty/(column_penalty+group_gain) if l1 else None
    return dict(columns=n,groups=g,nonsingletons=sum(s>1 for s in sizes),
                same_weights=not l1,group_sizes=sorted(sizes),weight_L1=float(l1),
                tv=float(l1/2),max_group_base=float(max(mass)),max_group_grouped=1/g,
                max_column_base=1/n,max_column_grouped=float(max(plan.grouped)),
                group_hhi_base=float(base_group),group_hhi_grouped=1/g,
                effective_groups_base=float(1/base_group),effective_groups_grouped=g,
                column_hhi_base=1/n,column_hhi_grouped=float(hhi(plan.grouped)),
                effective_columns_base=n,effective_columns_grouped=float(1/hhi(plan.grouped)),
                toy_break_even_correlation=float(threshold) if l1 else None,
                plan_sha256=plan.digest)

MONTHS=tuple(y*100+m for y in range(2009,2026) for m in range(1,13))
WINDOWS=(('full',0,204),('early',0,96),('late',96,204))
COSTS=(0,10,25,50)


def gates(plan):
    n,g=len(plan.ids),len(plan.groups)
    sizes=[len(group) for group in plan.groups]
    tv=sum(abs(a-b) for a,b in zip(plan.grouped,plan.base))/2
    checks={'identical_weights':tv>0,'few_columns':n>=20,'few_groups':g>=20,
            'few_multis':sum(s>1 for s in sizes)>=5,
            'low_effective_groups':n*n>=10*sum(s*s for s in sizes),
            'small_displacement':tv>=F(1,20)}
    return [k for k,ok in checks.items() if not ok]


def settle(x,w,bp):
    require(bp in COSTS and len(w)==x.shape[1] and len(x)>1,'cost definition')
    require(all(v>0 for v in w) and sum(w)==1,'weight normalization')
    w=np.asarray(w,dtype=float)
    gross=x@w
    l1=np.r_[1.,np.abs(x[:-1])@w]
    l1[-1]+=1.
    return gross,gross-.01/12-l1*(bp/10000),l1


def ratio(a,b):
    require(a.shape==b.shape and a.ndim==1 and len(a)>1,'paired rows')
    va,vb=a.var(ddof=1),b.var(ddof=1)
    require(np.ptp(a)>0 and np.ptp(b)>0 and va>0 and vb>0 and
            np.isfinite([va,vb,va/vb]).all(),'undefined variance')
    return float(va/vb)


def window(x,plan):
    costs={}
    for bp in COSTS:
        a,an,ta=settle(x,plan.grouped,bp)
        b,bn,tb=settle(x,plan.base,bp)
        # A fixed monthly carry leaves variance exactly unchanged. Avoid changing
        # a strict decision at equality solely through floating subtraction.
        costs[str(bp)]=ratio(an,bn) if bp else ratio(a,b)
    return dict(n=len(x),gross_ratio=ratio(a,b),net_ratios=costs,
                annualized_reset_L1_group=float(12*ta.mean()),
                annualized_reset_L1_control=float(12*tb.mean()))


def fictional_plan():
    ids=tuple(f'SYNTH_{i:02d}' for i in range(25))
    return make_plan(ids,tuple(zip(ids[:10:2],ids[1:10:2])))


def evaluate(x,plan,*,columns,months,unit,expected_digest):
    """Pure arithmetic kernel. Does not load inputs, certify permissions or verify novelty."""
    require(type(plan) is Plan and plan==fictional_plan(),'STOP_PRIOR_FULL_MACHINE_QC')
    require(plan.digest==expected_digest,'weight mismatch')
    require(not gates(plan),'structure')
    require(tuple(columns)==plan.ids,'columns')
    require(tuple(months)==MONTHS and all(type(t) is int for t in months),'calendar')
    require(unit=='decimal_simple','unit')
    require(type(x) is np.ndarray and x.dtype.kind=='f' and
            x.shape==(len(MONTHS),len(plan.ids)) and np.isfinite(x).all(),'incomplete panel')
    with np.errstate(over='raise',invalid='raise',divide='raise'):
        stats={name:window(x[start:end].astype(float),plan) for name,start,end in WINDOWS}
    veto=[]
    for key,row in stats.items():
        v=row['gross_ratio']
        if (v>.90 if key=='full' else v>=1):
            veto.append(key+'_gross')
        veto.extend(key+'_'+bp for bp,c in row['net_ratios'].items() if c>=1)
    return dict(windows=stats,veto=veto,alpha_found=False,verified_days=0,
                capital_authorized=False)
