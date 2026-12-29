"""Recompute the joint confidence budget without fitting, pooling or reranking."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from oracle15 import checked, HERE, policy, interval
from family15 import summarize


def unique(pairs):
    obj=dict(pairs)
    if len(obj)!=len(pairs):
        raise ValueError('duplicate key')
    return obj


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def check(ok):
    if not ok:
        raise ValueError("inconsistent record")


def validate(row,n,fields,q):
    x=row["hits"]
    check(row["rate"]==x/n)
    lo,hi=interval(x,n,q)
    check(abs(row[fields[0]]-lo)<1e-12 and abs(row[fields[1]]-hi)<1e-12)
    return x


def a(folder):
    doc=read(folder/'results.json')
    check(doc['family']==864 and doc['reps']==65536 and doc['tail']==.025/864)
    check(len(doc['experiments'])==2)
    for j,part in enumerate(doc['experiments']):
        check(part["summary"]["lengths"]==[[80,56,56],[320,224,224]][j])
        check(len(part['cells'])==12)
        for i,seed in enumerate((150169,150269)):
            for k,dgp in enumerate('normal t3 garch ar50 cross70 skew'.split()):
                obj=part['cells'][f'{seed}/{dgp}']
                check(len(obj)==4)
                for m,method in enumerate('hac6 student sign4 cantelli'.split()):
                    check(len(obj[method])==9)
                    for e,label in enumerate('single1 single2 single3 all_zero null1 null2 null3 power25 power50'.split()):
                        x=validate(obj[method][label],65536,['lo','hi'],doc['tail'])
                        yield (i,j,k,m,e),x,65536


def b(folder):
    for i,n in enumerate([32768,65536]):
        doc=read(folder/f'stage{i}.json')
        check(doc['stage']==i and doc['tail']==.025/1024)
        for r in doc['cells']:
            k='normal student3 ar65 lag_scale prefix80 common_intercept negative_jump positive_jump'.split().index(r['law'])
            m='hac6 t_iid sign sym_e'.split().index(r['method'])
            e='zero_1 zero_2 zero_3 all_zero only_zero_1 only_zero_2 only_zero_3 power'.split().index(r['event'])
            check(r['n']==n)
            yield (i,r['length'],k,m,e),validate(r,n,['lower','upper'],doc['tail']),n


def reconcile(folder):
    policy()
    out={}
    for name,r in read(HERE/'peer_locks.json').items():
        role=name[:2]
        if role in ('01','06'):
            path=folder/name
            checked(path/'preregistration.json',r['sha256'])
            records=list((a if role=='01' else b)(path))
            d=dict((key,x) for key,x,n in records)
            for key,x,n in records:
                e=key[-1]
                if 4<=e<=6:
                    check(x<=d[key[:-1]+(e-4,)])
                if e==3:
                    check(x<=min(d[key[:-1]+(j,)] for j in range(3)))
            out[role]=summarize(role,records)
    check(set(out)=={'01','06'})
    return out


if __name__=="__main__":
    print(json.dumps(reconcile(HERE.parent),indent=2,allow_nan=False))
