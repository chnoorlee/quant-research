"""No market data. Reconstruct components using union-find and exact fractions."""
from collections import Counter, defaultdict
from fractions import Fraction
import json
from grouping16 import read


def partition(ids, edges):
    parent={x:x for x in ids}
    def root(x):
        while parent[x]!=x:
            x=parent[x]
        return x
    for a,b,_ in edges:
        x,y=root(a),root(b)
        parent[max(x,y)]=min(x,y)
    out=defaultdict(list)
    for x in sorted(ids):
        out[root(x)].append(x)
    return dict(out)


def check_calendar(year, months, identifiers, g):
    """Synthetic ID and month schema only, never receive values."""
    if type(year)!=int or year<2009:
        raise ValueError('ineligible year')
    if list(months)!=[f'{year}-{m:02d}' for m in range(1,13)]:
        raise ValueError('noncalendar interval')
    if sorted(identifiers)!=sorted(g['included']):
        raise ValueError('constituent mismatch')
    if any(r['earliest_year']>year for r in g['included'].values()):
        raise ValueError('proxy embargo')


def diagnose(g):
    ids=g['included']
    edges=g['edges']
    groups=partition(ids,edges)
    if groups!=g['groups'] or set(ids)!=set(g['weights']):
        raise ValueError('component mismatch')
    sizes=Counter(map(len,groups.values()))
    mass=Fraction(1,len(groups))
    for members in groups.values():
        for k in members:
            a,b,d=map(Fraction,g['weights'][k])
            if (a,b,d)!=(Fraction(1,len(ids)),mass/len(members),b-a):
                raise ValueError('weight mismatch')
    study_only=[e for e in edges if 'author_year_journal' in e[2] or 'doi_family_lead' in e[2]]
    study_groups=partition(ids,study_only)
    bridges=[]
    for i,(a,b,evidence) in enumerate(edges):
        if len(partition(ids,edges[:i]+edges[i+1:]))>len(groups):
            bridges.append([a,b])
    fragile=[]
    for k in sorted(ids):
        without=partition(set(ids)-{k},[e for e in edges if k not in e[:2]])
        if len(without)>len(groups):
            fragile.append(k)
    return dict(size_histogram=dict(sorted(sizes.items())),edges=len(edges),
                study_only_components=len(study_groups),
                mechanism_only_edges=len(edges)-len(study_only),
                bridges=bridges,articulation_points=fragile,
                maximum_column_multiplier=str(mass*len(ids)),
                minimum_column_multiplier=str(mass*len(ids)/max(sizes)),
                group_mass=str(mass),largest_baseline_mass=str(Fraction(max(sizes),len(ids))),
                max_earliest_year=max(v['earliest_year'] for v in ids.values()))


if __name__=='__main__':
    print(json.dumps(diagnose(read('graph.json')),indent=2,sort_keys=True))
