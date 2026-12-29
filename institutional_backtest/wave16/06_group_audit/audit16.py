"""Offline, receipt and bibliographic checks only. No economic input path."""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
from math import sqrt
from statistics import variance

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MONTHS = tuple(range(2016*12, 2026*12))


def require(test, why):
    if not test:
        raise ValueError(why)


def pinned(path, digest):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, 'changed evidence')
    return raw


def graph(rows):
    """Tuples are (id, canonical paper, exclusive mechanism, implementation)."""
    rows = list(rows)
    require(rows and all(len(r)==4 and all(type(x) is str and x and x==x.strip()
        for x in r) for r in rows), 'missing key')
    require(all(len({r[j] for r in rows})==len(rows) for j in (0,3)), 'duplicate')
    parts = []
    for key,paper,mechanism,_ in sorted(rows):
        labels = {('p',paper), ('m',mechanism)}
        members = {key}
        keep = []
        for old, group in parts:
            if labels & old:
                labels |= old
                members |= group
            else:
                keep.append((old,group))
        parts = keep + [(labels,members)]
    return sorted(tuple(sorted(group)) for _,group in parts)


def weights(groups):
    require(len(groups)>=4 and len({len(g) for g in groups})>1 and all(groups),
            'insufficient contrast')
    n = sum(map(len,groups))
    w = {k:F(1,len(groups)*len(g)) for g in groups for k in g}
    require(len(w)==n and sum(w.values())==1,'nonpartition')
    return w


def distance(w):
    return sum(abs(x-F(1,len(w))) for x in w.values())/2


def exposure(lock, receipt, prior):
    a,b,c = (receipt[k] for k in ('tag_pointer','main_pointer','main_card'))
    require(all(x['status']==200 and x['length']==132 and x['oid']==lock['oid']
                and x['size']==lock['size'] for x in (a,b)), 'identity')
    require(a['commit']==lock['revision'] and b['commit']==c['commit']
            and a['sha256']==b['sha256'], 'revision')
    require(c['status']==200 and all(c[k] is True for k in ('cc','cc_link','exact','tag')),
            'no card evidence')
    require(prior['sha256_read']==a['oid'] and prior['bytes_read']==a['size']
            and prior['http']==200 and prior['month_breaks']==0, 'unresolved history')
    def month(s):
        return 12*int(s[:4])+int(s[5:7])-1
    start,end = map(month,(prior['first'],prior['last']))
    require(end-start+1==prior['rows'] and prior['series']==212,'coverage')
    return sum(start<=m<=end for m in MONTHS)


def metadata(rows, other):
    require(sorted(rows)==sorted(r[:3] for r in other['metadata']) and
            len(rows)==len({r[0] for r in rows})==212,'catalogue mismatch')
    ids = {k for k,y,e in rows if max(y,e)<=2014}
    groups = [tuple(x for x in v if x in ids) for v in other['bibliography_keys'].values()]
    groups = [g for g in groups if g]
    w = weights(groups)
    return dict(year_proxy_count=len(ids), excluded=212-len(ids),
                proxy_only_covered=len(w), missing=len(ids)-len(w),
                missing_ids_sha256=sha256('\n'.join(sorted(ids-set(w))).encode()).hexdigest(),
                covered_key_size_counts=dict(Counter(map(len,groups))),
                covered_only_total_variation=str(distance(w)), actual_components=None)


def risk(months, x, y, unit):
    require(tuple(months)==MONTHS and len(x)==len(y)==120 and unit=='percent',
            'calendar or scale')
    require(all(type(z) in (int,F) for z in [*x,*y]),'synthetic rational inputs only')
    a,b = ([F(z,100) for z in seq] for seq in (x,y))
    v,w = variance(a),variance(b)
    require(min(v,w)>0,'degenerate')
    d = variance([i-j for i,j in zip(a,b)])
    return dict(group_sd=sqrt(v), column_sd=sqrt(w), difference_sd=sqrt(d),
                correlation=float(v+w-d)/(2*sqrt(v*w)), ratio=str(v/w))


def synthetic():
    # Three linked sleeves and three singletons. Shared paper then shared mechanism.
    rows = list(zip('abcdef','112345','xyyuvw','ABCDEF'))
    parts = graph(rows)
    w = weights(parts)
    out = {}
    for label,load in [('aligned',[1]*6),('cancel',[1,1,1,-1,-1,1]),
                       ('partial',[1,1,1,-1,-1,F(3,2)]),
                       ('concentrate',[1,1,-1,1,1,1])]:
        col = F(sum(load),6)
        mix = sum(w[k]*l for k,l in zip('abcdef',load))
        seq = [(-1)**m for m in MONTHS]
        try:
            out[label] = risk(MONTHS,[mix*z for z in seq],[col*z for z in seq],'percent')
        except ValueError as exc:
            if str(exc)!='degenerate' or label!='cancel' or mix!=0:
                raise
            out[label] = dict(status='BLOCKED_ZERO_VARIANCE')
    # A long/short pair and its opposite, both from flat and equal weighted.
    orders = [[F(1,2),-F(1,2)],[-F(1,2),F(1,2)]]
    gross = sum(abs(x) for r in orders for x in r)
    net = sum(abs(sum(r)) for r in zip(*orders))
    return dict(parts=parts, distance=str(distance(w)), risks=out,
                separate_cost_bp=int(10*gross), crossed_cost_bp=int(10*net))


def audit():
    lock = json.loads(pinned(HERE/'lock.json','f1f6410a693449589b6c3bebf7650b7cf44a32d689f47fd5779b655be136ff73'))
    rec = json.loads(pinned(HERE/'receipts.json','adc76ce385c3b95ff1fe33fe329bf602992cb25abb56d8500b3dfae010a18e84'))
    folder = ROOT/'wave13/06_public_data_viability'
    prior = json.loads(pinned(folder/'aggregate_check.json',lock['check']))
    pinned(folder/'aggregate_probe.py',lock['probe'])
    rows = json.loads(pinned(ROOT/'wave14/02_osap_metadata_review_a/catalogue.json',lock['catalogue']))
    other = json.loads(pinned(ROOT/'wave14/03_osap_metadata_review_b/metadata.json',
        '162b83b8c6c192322473505fab2f5321ed53176901b54c3970c1fd204e04e184'))
    return dict(prior_machine_overlap_months=exposure(lock,rec,prior),
                bibliography=metadata(rows,other), synthetic=synthetic(),
                status='BLOCKED', real_read_allowed=False, capital=0,
                blocks=['machine exposure','upstream rights','supervisor clearance',
                        'incomplete graph','unverified unit and mapping'])


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,sort_keys=True))
