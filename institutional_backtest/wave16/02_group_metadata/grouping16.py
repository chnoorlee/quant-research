"""Offline structural calculations only. IDs and bibliographic metadata."""
import hashlib
from fractions import Fraction as F
from itertools import combinations
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
CAT = ROOT.parents[1]/'wave14/02_osap_metadata_review_a/catalogue.json'
COLUMNS = ['id','authors','year','end','journal','category','definition_sha256']


def read(name):
    return json.loads((ROOT/name).read_text())


def derive(rows):
    allowed = {'Acronym','Cat.Signal','Authors','Year','SampleEndYear','Journal','Cat.Economic','LongDescription'}
    if any(set(r)!=allowed or r['Cat.Signal']!='Predictor' for r in rows):
        raise ValueError('unsafe schema')
    values = [[r['Acronym'],r['Authors'],r['Year'],r['SampleEndYear'],r['Journal'],
               r['Cat.Economic'],hashlib.sha256(r['LongDescription'].encode()).hexdigest()] for r in rows]
    return sorted(values)


def tokens(mapping):
    out = {}
    for members, label in mapping.items():
        for k in members.split():
            if k in out:
                raise ValueError('duplicate mapping')
            out[k] = label
    return out


def normalize(authors):
    return ' '.join(re.findall('[a-z0-9]+',authors.lower().replace(' and ', ' ')))


def components(ids, edges):
    adj = {k:set() for k in ids}
    for a,b,_ in edges:
        adj[a].add(b)
        adj[b].add(a)
    seen,groups = set(),{}
    for origin in sorted(ids):
        if origin in seen:
            continue
        todo,group = [origin],set()
        while todo:
            k=todo.pop()
            if k not in group:
                group.add(k)
                todo.extend(adj[k]-group)
        groups[origin]=sorted(group)
        seen.update(group)
    return groups


def weights(groups):
    g=len(groups)
    n=sum(map(len,groups.values()))
    if not n or not g or not all(groups.values()):
        raise ValueError('empty group')
    base=F(1,n)
    target={x:F(1,g*len(group)) for group in groups.values() for x in group}
    if len(target)!=n or sum(target.values())!=1:
        raise ValueError('partition')
    tv=sum(abs(w-base) for w in target.values())/2
    eff=1/sum(F(len(v),n)**2 for v in groups.values())
    multi=sum(len(v)>1 for v in groups.values())
    return dict(N=n,G=g,multi=multi,largest=max(map(len,groups.values())),
                tv=float(tv),tv_exact=str(tv),baseline_effective_groups=float(eff),
                grouped_effective_groups=g,baseline_effective_columns=n,
                grouped_effective_columns=float(1/sum(w*w for w in target.values())),
                structural_pass=g>=20 and multi>=5 and eff>=10 and tv>=F(1,20),
                weights={x:[str(base),str(w),str(w-base)] for x,w in sorted(target.items())})


def screen(year,end,journal):
    reasons=[]
    if max(year,end)>2007:
        reasons.append('year_after_2007')
    if journal in ('WP','Other','Book','') or not journal:
        reasons.append('journal_not_identified')
    if end>=year:
        reasons.append('endpoint_chronology_unresolved')
    return reasons


def build(rows, policy):
    if [[r[0],r[2],r[3]] for r in rows]!=json.loads(CAT.read_text()) or len(rows)!=212:
        raise ValueError('catalogue mismatch')
    doi=tokens(policy['doi_leads'])
    veto=tokens(policy['conflicts'])
    families=policy['mechanisms']
    keys={r[0] for r in rows}
    if not (set(doi)|set(veto)|{x for v in families.values() for x in v.split()})<=keys:
        raise ValueError('unknown identifier')
    included,excluded,studies={}, {}, {}
    for k,author,year,end,journal,category,description in rows:
        reasons=screen(year,end,journal)
        if k in veto:
            reasons.append(veto[k])
        if reasons:
            excluded[k]=reasons
            continue
        normalized=normalize(policy['author_aliases'].get(author,author))
        study=(normalized,year,journal)
        studies.setdefault(study,set()).add(end)
        included[k]=dict(proxy=study,doi_lead=doi.get(k),earliest_year=max(year,end)+2,
                         uncertainty='abbreviated_authors' if 'et al' in author else 'proxy_only')
    if any(len(s)>1 for s in studies.values()):
        raise ValueError('unresolved same-study horizon')
    edges=[]
    for a,b in combinations(sorted(included),2):
        reasons=[]
        if included[a]['proxy']==included[b]['proxy']:
            reasons.append('author_year_journal')
        if a in doi and doi[a]==doi.get(b):
            reasons.append('doi_family_lead')
        reasons.extend('mechanism:'+name for name,v in families.items() if {a,b}<=set(v.split()))
        if reasons:
            edges.append([a,b,reasons])
    groups=components(included,edges)
    return dict(included=included,excluded=excluded,edges=edges,groups=groups,
                **weights(groups),read_permitted=False,strict_admissions=0)


if __name__=='__main__':
    print(json.dumps(build(read('metadata.json'),read('policy.json')),sort_keys=True,indent=1))
