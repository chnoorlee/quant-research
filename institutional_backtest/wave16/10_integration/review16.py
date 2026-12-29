"""Independent crosswalk. Pure metadata and precomputed synthetic evidence."""
from pathlib import Path
import json
import sys
from fractions import Fraction as F
from itertools import combinations
sys.path.insert(0,str(Path(__file__).resolve().parent))
from director16 import HERE, read, freeze, result, require, stats, unique


def load(folder,name):
    return json.loads((folder/name).read_bytes(),object_pairs_hook=unique)


def check_engine(a,ref):
    require(a['permission'] is False and a['returns_read'] is False and a['stops']==[])
    require(a['components']==ref['components'])
    require(a['edge_reasons']==[[u,v,sorted({t.split(':')[0] for t in reasons})]
                                for u,v,reasons in ref['edges']])
    w=ref['metrics']
    require(a['exact_weights']==[[i,w['base_weight'],v] for i,v in w['group_weights'].items()])


def pairs(components,keep):
    return {pair for group in components for pair in combinations(sorted(set(group)&keep),2)}


def compare(ref,b):
    require(b['read_permitted'] is False and b['strict_admissions']==0)
    all_a=set(ref['metrics']['group_weights'])
    keep=set(b['included'])
    groups=list(b['groups'].values())
    other=stats(groups)
    require(set(other['group_weights'])==keep and keep<all_a and b['G']==other['g'])
    require(all(b['weights'][k][:2]==[other['base_weight'],v]
                for k,v in other['group_weights'].items()))
    require(set(b['excluded'])&keep==set() and len(b['excluded'])+len(keep)==212)
    both=pairs(ref['components'],keep)
    alt=pairs(groups,keep)
    return dict(only_director={k:b['excluded'][k] for k in sorted(all_a-keep)},
                review_N=len(keep),review_G=len(groups),common_pairs=len(both&alt),
                director_only_pairs=sorted([list(p) for p in both-alt]),
                review_only_pairs=sorted([list(p) for p in alt-both]),
                scope="Restricted co-membership after closure. No new graph or weights adopted.")


def audit(root):
    policy,docs,stop,prior=freeze()
    ref=result()
    one=root/'01_group_weight_engine'
    two=root/'02_group_metadata'
    six=root/'06_group_audit'
    require((one/'preregistration.json').read_bytes()==(HERE/'preregistration.json').read_bytes())
    check_engine(load(one,'graph.json'),ref)
    rows=load(two,'metadata.json')
    require(sorted((x[0],x[2],x[3]) for x in rows)==
            sorted(tuple(x[:3]) for x in docs['metadata.json']['metadata']))
    diff=compare(ref,load(two,'graph.json'))
    excluded=diff["only_director"]
    require(len(excluded)==9)
    weights=ref["metrics"]["group_weights"]
    groups={k:g for g in ref["components"] for k in g}
    diff["excluded_detail"]={k:dict(authors=a,publication_proxy=y,sample_year=t,journal=j,
        category=c,definition_digest=d,component=groups[k],column_weight="1/138",
        group_weight=weights[k],review_weight=None) for k,a,y,t,j,c,d in rows if k in excluded}
    review=load(two,"graph.json")
    diff["common_weight_crosswalk"]={k:dict(director=["1/138",weights[k]],
        review=review["weights"][k][:2]) for k in sorted(review["included"])}
    independent=load(six,'evidence.json')
    toy=independent['synthetic']['risks']['partial']
    require(toy['correlation']==1 and F(toy['ratio'])==F(9,100))
    require(independent['prior_machine_overlap_months']==120 and
            independent['bibliography']['missing']==67)
    receipts=load(six,'receipts.json')
    require(independent['real_read_allowed'] is False and independent['status']=='BLOCKED')
    for k in ('tag_pointer','main_pointer'):
        r=receipts[k]
        require(r['oid']==policy['oid']==prior['sha256_read'] and
                r['length']==132 and r['size']==prior['bytes_read'])
    require(prior['first'][:7]=='1926-01' and prior['last'][:7]=='2025-12' and
            prior['month_breaks']==0 and prior['rows']==1200)
    return dict(id=policy['id'],director_graph=ref['graph_sha256'],engine_matched=True,
                reviewer_partition=diff,prior_machine_overlap_months=204,
                audit_subperiod_overlap_months=independent['prior_machine_overlap_months'],
                rights_independently_cleared=False,disposition=stop['reason'],
                additional_veto="IDENTITY_AND_HORIZON_DISAGREEMENT",permission=False,
                empirical_tests=0)


if __name__=="__main__":
    print(json.dumps(audit(HERE.parent),indent=2,allow_nan=False))
