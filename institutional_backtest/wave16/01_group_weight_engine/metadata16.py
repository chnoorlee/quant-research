"""Offline reproduction using only local pinned bibliographic metadata."""
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json
from group16 import require,make_plan,structure,gates,fingerprint

ROOT=Path(__file__).resolve().parent
PIN='54b636b9aa8cd6c36b75ba873b07566553868dd3ac55bb19b7fce5f42fbf1723'


def pinned(path,digest):
    body=path.read_bytes()
    require(sha256(body).hexdigest()==digest,'metadata changed')
    return json.loads(body)


def derive():
    policy=pinned(ROOT/'preregistration.json',PIN)
    a='wave14/03_osap_metadata_review_b/metadata.json'
    b='wave15/03_metadata_completion_b/evidence.json'
    prior=pinned(ROOT.parents[1]/a,policy['pins'][a])
    check=pinned(ROOT.parents[1]/b,policy['pins'][b])['rows']
    require(prior['metadata_fields']==['Acronym','Year','SampleEndYear','Sign'],'schema')
    rows=prior['metadata']
    require(len({r[0] for r in rows})==len(rows)==212,'universe')
    pool=set()
    for k,y,end,sign in rows:
        require(type(y) is int and type(end) is int and sign in (-1,1),'definition')
        if max(y,end)<=2007:
            pool.add(k)
    require(len(check)==139 and {r['id'] for r in check}==pool,'cross-check')
    pool.remove('AOP')
    ids=tuple(sorted(pool))
    families=defaultdict(set)
    for row in check:
        k=row['id']
        if k not in pool:
            continue
        require(row['citation_key'],'citation')
        families['citation',row['citation_key']].add(k)
        if row['doi']:
            families['doi',row['doi'].casefold()].add(k)
    for i,links in enumerate(policy['mechanism_links']):
        families['mechanism',i]=pool.intersection(links)
    edges=defaultdict(set)
    for (reason,_),members in families.items():
        for pair in combinations(sorted(members),2):
            edges[pair].add(reason)
    reasons=[[i,j,sorted(edges[i,j])] for i,j in sorted(edges)]
    plan=make_plan(ids,sorted(edges))
    weights=[[k,str(u),str(v)] for k,u,v in zip(ids,plan.base,plan.grouped)]
    return dict(scope='metadata only, pending independent review',graph_sha256=fingerprint([ids,reasons]),
                component_sha256=fingerprint(plan.groups),weight_sha256=fingerprint(weights),
                edge_count=len(reasons),edge_reasons=reasons,components=plan.groups,
                exact_weights=weights,structure=structure(plan),stops=gates(plan),
                returns_read=False,permission=False)


if __name__=='__main__':
    print(json.dumps(derive(),indent=2))
