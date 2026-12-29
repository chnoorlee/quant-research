"""Metadata-only dual-review referee. It never reads a return panel or grants release."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from census14 import digest

HERE=Path(__file__).resolve().parent
FILE_SHA='fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58'
PLAN='502dafae99837a8e1945ff8cc4a6660f600bbc6a81e0d7639908c2467e1c9d1d'
POLICY='280e2b4ac0a402f5eee2ba483742541c2d0ba1a3ec16a19968379bc54d80d17e'
HEADER={'reviewer','inventory','file_sha','plan','policy','blinded','rows'}
ITEM={'doi','mechanism','sample_end','first_public','publication','sign','primary',
      'original_direction','prior_clear','novel','original'}
EVIDENCE={'sample_end','first_public','publication','original_direction','prior_clear'}
REASONS={'missing_primary','unknown_dates','late','replication','direction','prior','disagreement'}


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def unique(items):
    require(len(dict(items))==len(items),'duplicate field')
    return dict(items)


def pinned(path,pin):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=2_000_000,'input')
    raw=path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==pin,'receipt')
    return raw


def validate_evidence(proofs):
    require(type(proofs) is dict and set(proofs)==EVIDENCE,'proof coverage')
    for rec in proofs.values():
        require(set(rec)=={'url','locator','sha256'},'reference fields')
        url=urlsplit(rec['url'])
        require(url.scheme=='https' and url.hostname and not url.username and not url.password
                and not url.query and not url.fragment,'https evidence')
        require(re.fullmatch('[a-f0-9]{64}',rec['sha256']) and len(set(rec['sha256']))>1,'digest')
        require(re.fullmatch('[A-Za-z0-9_.:-]{1,64}',rec['locator']),'location')


def normalized(row):
    require(type(row) is dict,'entry')
    if set(row)=={'exclude'}:
        require(row['exclude'] in REASONS,'exclusion')
        return None
    require(set(row)==ITEM,'non-metadata or incomplete row')
    validate_evidence(row['primary'])
    for flag in ('original_direction','novel','prior_clear','original'):
        require(row[flag] is True,'attestation')
    require(type(row['sign']) is int and row['sign'] in (-1,1),'orientation')
    require(re.fullmatch(r'10\.[0-9]{4,9}/[a-z0-9._;()/:+-]+',row['doi']),'canonical DOI')
    require(re.fullmatch('[a-z][a-z0-9_-]*',row['mechanism']),'canonical mechanism')
    require(re.fullmatch(r'[12][0-9]{3}-(0[1-9]|1[0-2])',row['sample_end']),'exact sample month')
    for field in ('first_public','publication'):
        require(date.fromisoformat(row[field]).isoformat()==row[field],'full date')
    latest=max(row['sample_end'],row['first_public'][:7],row['publication'][:7])
    y,m=map(int,latest.split('-'))
    require(latest<='2007-12' and (2009-y)*12-m>=12,'cutoff or embargo')
    return {k:row[k] for k in ITEM-{'primary'}}


def components(rows):
    # Connected components of the DOI/mechanism bipartite graph, independent of input order.
    from collections import defaultdict
    index=defaultdict(set)
    for name,r in rows.items():
        for tag in ('doi','mechanism'):
            index[tag,r[tag]].add(name)
    groups=[]
    unseen=set(rows)
    while unseen:
        stack=[min(unseen)]
        members=set()
        while stack:
            item=stack.pop()
            if item not in unseen:
                continue
            unseen.remove(item)
            members.add(item)
            for tag in ('doi','mechanism'):
                stack.extend(index.pop((tag,rows[item][tag]),()))
        groups.append(sorted(members))
    return groups


def compare(a,b,names_sha,count,manual):
    require(set(a)==set(b)==HEADER and a['reviewer']=='02' and b['reviewer']=='03','two reviewers')
    for doc in (a,b):
        require(doc['blinded'] is True and doc['plan']==PLAN and doc['file_sha']==FILE_SHA
                and doc['policy']==POLICY,'source binding')
        rows=doc['rows']
        require(type(rows) is dict and len(rows)==count and all(
            re.fullmatch('[A-Za-z0-9_]+',s) for s in rows),'inventory')
        require(digest(sorted(rows))==doc['inventory']==names_sha,'changed census')
    admitted={}
    rejected={}
    for symbol in sorted(a['rows']):
        left,right=(normalized(x['rows'][symbol]) for x in (a,b))
        if not left or not right:
            rejected[symbol]='not_joint'
        elif symbol in manual:
            rejected[symbol]='prior_overlap_requires_external_adjudication'
        elif left!=right:
            rejected[symbol]='review_disagreement'
        else:
            admitted[symbol]=left
    groups=components(admitted)
    for group in groups:
        for k in group[1:]:
            rejected[k]='duplicate:'+group[0]
    winners=[g[0] for g in groups]
    return dict(provisional=winners,excluded=rejected,minimum_met=len(winners)>=20,
                contract_binding=digest([a,b]),
                provisional_sha=digest(winners),return_access=False,verified_days=0)


def read_review(path,pin):
    require(path.name in ('review02.json','review03.json'),'review filename')
    return json.loads(pinned(path,pin),object_pairs_hook=unique)


def review(a,b):
    meta=json.loads(pinned(HERE/'census.json','f69cb57e3a29db92777c5153c6c311070c62d49fec1dd270892e8dd39a4ac729'))
    manual=set(sum(meta['manual_prior_checks'].values(),[]))
    return compare(a,b,meta['names_sha'],meta['documentation_names'],manual)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('pin02')
    parser.add_argument('pin03')
    args=parser.parse_args()
    try:
        result=review(read_review(Path('review02.json'),args.pin02),
                      read_review(Path('review03.json'),args.pin03))
    except Exception:
        result=dict(status='absent_or_invalid_metadata',return_access=False)
    print(json.dumps(result,indent=2,sort_keys=True))
    raise SystemExit(2)
