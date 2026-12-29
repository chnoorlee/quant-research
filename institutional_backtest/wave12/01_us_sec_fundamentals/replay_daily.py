"""One declared historical compatibility probe, never a forward observation."""
from pathlib import Path
from capture import capture,BASE
from daily_receipt import append,check
from delay import read_index
import json
import sys


def replay(folder):
    name='master.20160909.idx'
    source=folder/name
    if not folder.exists():
        capture(folder,{name:BASE+'Archives/edgar/daily-index/2016/QTR3/'+name})
    meta=json.loads((folder/'sources.jsonl').read_text())
    if meta.get('status')!=200:
        return dict(source=meta,status='unavailable',prospective_days=0)
    root=folder/'chain'
    if not root.exists() or not any(root.iterdir()):
        append(root,source)
    tip=check(root)[0]
    snapshot=json.loads((root/'00000001'/'receipt.json').read_text())['index']
    if snapshot['sha256']!=meta['sha256']:
        raise ValueError('daily source hash mismatch')
    daily={r for r in read_index(source) if str(r[2])=='2016-09-09'}
    qtr={r for r in read_index(folder.parent/'extra/2016q3.idx') if str(r[2])=='2016-09-09'}
    return dict(source=meta,index=snapshot,tip=tip,prospective_days=0,
                daily_only=len(daily-qtr),quarterly_only=len(qtr-daily),matched=len(qtr&daily))


if __name__=='__main__':
    result=replay(Path(sys.argv[1]))
    print(json.dumps(result,indent=2))
