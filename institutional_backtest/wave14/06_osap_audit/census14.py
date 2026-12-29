"""Read only the reviewers' non-performance documentation projections, in sibling worker layout."""
from pathlib import Path
import hashlib
import json
from collections import Counter
HERE=Path(__file__).resolve().parent


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def read(role,file):
    path=HERE.parents[3]/role/'institutional_backtest/wave14'/role/file
    raw=path.read_bytes()
    return json.loads(raw),hashlib.sha256(raw).hexdigest()


def census():
    names,code_sha=read('02_osap_metadata_review_a','names.json')
    doc,meta_sha=read('03_osap_metadata_review_b','metadata.json')
    if doc['url']!='https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/dd1054254c4501776432caa6d7ce5ecd9586f6a9/SignalDoc.parquet':
        raise ValueError('revision')
    if meta_sha!='162b83b8c6c192322473505fab2f5321ed53176901b54c3970c1fd204e04e184' or code_sha!='63254e5a184a6258b4934d46f573251eca752dc56e807b6fc3e4f99f9c8bd7b2':
        raise ValueError('source drift')
    if doc['metadata_fields']!=['Acronym','Year','SampleEndYear','Sign']:
        raise ValueError('unapproved fields')
    rows=[dict(zip(doc['metadata_fields'],v,strict=True)) for v in doc['metadata']]
    ids=sorted(r['Acronym'] for r in rows)
    if len(ids)!=len(set(ids)) or len(ids)!=212 or any(not i.isascii() for i in ids):
        raise ValueError('census')
    flags={'style':['Size','BM','BMdec','OperProf','Investment'],
           'prior_price':['STreversal','Mom12m','ResidualMomentum','High52','Illiquidity','RealizedVol']}
    return dict(code_sha=code_sha,projection_sha=meta_sha,documentation_names=len(ids),
                names_sha=digest(ids),script_names=len(set(names)),script_only=len(set(names)-set(ids)),
                names_missing_from_scripts=len(set(ids)-set(names)),name_overlap=len(set(ids)&set(names)),
                year_screen_upper=sum(max(r['Year'],r['SampleEndYear'])<=2007 for r in rows),
                author_orientation=dict(Counter(str(r['Sign']) for r in rows)),
                manual_prior_checks={k:sorted(set(v)&set(ids)) for k,v in flags.items()},
                exact_pool_verified=False,return_access=False)


if __name__=='__main__':
    print(json.dumps(census(),indent=2,sort_keys=True))
