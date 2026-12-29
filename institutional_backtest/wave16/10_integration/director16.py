"""Trace a terminal historical exposure and reproduce a metadata-only partition."""
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path
from hashlib import sha256
from itertools import combinations
import json

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
LOCK="54b636b9aa8cd6c36b75ba873b07566553868dd3ac55bb19b7fce5f42fbf1723"
STOP="17738fde0e67a7d143f6fd7a3934a59c243faf8baa0df751fea142cecfceacb3"


def require(cond):
    if not cond:
        raise ValueError("invalid evidence")


def unique(pairs):
    d=dict(pairs)
    require(len(d)==len(pairs))
    return d


def read(p,h):
    require(not p.is_symlink() and p.resolve().is_relative_to(BASE))
    b=p.read_bytes()
    require(sha256(b).hexdigest()==h)
    if p.suffix==".json":
        return json.loads(b,object_pairs_hook=unique)
    return b.decode()


def freeze():
    s=read(HERE/"preregistration.json",LOCK)
    a=read(HERE/"stop.json",STOP)
    docs={Path(p).name:read(BASE/p,h) for p,h in s["pins"].items()}
    old=docs["global_ledger.json"]
    require((old["total"],old["denominator"],old["survivors"],old["verified_days"])==(61,69,0,0))
    require(s["total"]==old["total"]+s["registered"]==62 and
            s["floor"]==old["denominator"]+max(s["registered"],s["reserved"])==70)
    proof={p:read(BASE/a["evidence"]/p,h) for p,h in a["pins"].items()}
    src=proof["aggregate_probe.py"]
    receipt=proof["aggregate_check.json"]
    require("pq.read_table(pa.BufferReader(raw),use_threads=False)" in src and
            "for k in panel.column_names:" in src and "pc.is_finite(col)" in src)
    require(receipt["sha256_read"]==s["oid"] and receipt["http"]==200 and
            receipt["series"]==212 and receipt["rows"]==1200 and receipt["month_breaks"]==0
            and receipt["last"][:7]=="2025-12" and a["return_access"] is False)
    return s,docs,a,receipt


def screen(meta,rows):
    require(len(meta)==len({x[0].casefold() for x in meta})==212)
    years={}
    for name,y,end,sign in meta:
        require(name.isascii() and type(y)==type(end)==int and type(sign) in (float,int)
                and sign in (-1,1) and 1800<y<2100 and 1800<end<2100)
        years[name]=max(y,end)
    ids={r["id"]:r for r in rows}
    require(len(ids)==len(rows)==139 and set(ids)=={k for k,t in years.items() if t<=2007})
    require(ids.pop("AOP")["journal_issue"]=="1998-06")
    return ids,dict(sorted((k,"LATE" if t>2007 else "AOP_CHRONOLOGY")
                           for k,t in years.items() if k not in ids))


def graph(rows,links):
    groups=defaultdict(set)
    for name,r in rows.items():
        require(r["citation_key"] and name==r["id"])
        groups["citation:"+r["citation_key"]].add(name)
        if r["doi"]:
            groups["doi:"+r["doi"].casefold()].add(name)
    for j,link in enumerate(links):
        require(len(set(link))==len(link)>=2 and set(link)<=set(rows))
        groups[f"mechanism:{j}"].update(link)
    adj={k:set() for k in rows}
    edges=defaultdict(list)
    for label,g in sorted(groups.items()):
        for u,v in combinations(sorted(g),2):
            adj[u].add(v)
            adj[v].add(u)
            edges[u,v].append(label)
    remaining=set(rows)
    components=[]
    while remaining:
        seen=set()
        todo=[min(remaining)]
        while todo:
            u=todo.pop()
            if u not in seen:
                seen.add(u)
                todo.extend(adj[u]-seen)
        components.append(sorted(seen))
        remaining-=seen
    return components,[[a,b,r] for (a,b),r in sorted(edges.items())]


def stats(groups):
    ids=[i for group in groups for i in group]
    n,g=len(ids),len(groups)
    require(n>0 and all(groups) and len(set(i.casefold() for i in ids))==n)
    w={i:F(1,g*len(group)) for group in groups for i in group}
    require(sum(w.values())==1)
    tv=sum(abs(x-F(1,n)) for x in w.values())/2
    h0=sum(F(len(group),n)**2 for group in groups)
    h1=F(1,g)
    a=sum(x*x for x in w.values())
    b=F(1,n)
    many=sum(len(group)>1 for group in groups)
    passed=n>=20 and g>=20 and 1/h0>=10 and many>=5 and tv>=F(1,20)
    # Equal variance columns, no cross-group covariance. Exact, no fitting.
    def rho(q):
        return (a-q*b)/(a-q*b+q*h0-h1) if q*h0>=h1 and a>q*b else None
    def ratio(r):
        return float(((1-r)*a+r*h1)/((1-r)*b+r*h0))
    return dict(n=n,g=g,multi=many,tv=float(tv),base_effective=float(1/h0),
                column_hhi=[float(b),float(a)],group_hhi=[float(h0),float(h1)],
                structural_only=passed,synthetic=dict(iid=ratio(0),shared=ratio(1),
                break_even=str(rho(F(1))) if rho(F(1))is not None else None,
                target=str(rho(F(9,10))) if rho(F(9,10))is not None else None),
                group_weights={i:str(w[i]) for i in sorted(w)},base_weight=str(b))


def result():
    s,docs,block,receipt=freeze()
    rows,excluded=screen(docs["metadata.json"]["metadata"],docs["evidence.json"]["rows"])
    groups,edges=graph(rows,s["mechanism_links"])
    weights=stats(groups)
    payload=dict(components=groups,edges=edges,metrics=weights,exclusions=excluded)
    digest=sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(candidate=s["id"],prior=s["prior"],new=1,total=s["total"],denominator=s["floor"],
                survivors=0,verified_days=0,capital=0,alpha_found=False,performance=None,
                empirical_evaluations=0,return_access=False,disposition=block["reason"],
                matched_prior_oid=receipt["sha256_read"],machine_unread_cells_certified=0,
                required_cells=204*len(rows),graph_sha256=digest,**payload)


if __name__=="__main__":
    print(json.dumps(result(),indent=2,allow_nan=False))
