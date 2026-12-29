"""Only repair two predeclared SEC history boundaries."""
import json
import re
import sys
from pathlib import Path

import acquire as a


def get(url, log):
    log.update(url=url,utc=a.datetime.now(a.timezone.utc).isoformat())
    req = a.urllib.request.Request(url, headers={'User-Agent':
        'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
    a.time.sleep(1)
    with a.urllib.request.urlopen(req,timeout=20) as response:
        raw = response.read()
    log['sha256'] = a.hashlib.sha256(raw).hexdigest()
    return json.loads(raw)


def patch(name, row):
    cik = a.NEW_IDS[name]
    prefix = f'CIK{cik:010}'
    base = 'https://data.sec.gov/submissions/'
    row['repair'] = [{}]
    index = get(base+prefix+'.json',row['repair'][0])
    if row['repair'][0]['sha256'] != row['sha256'] or int(index['cik']) != cik:
        raise ValueError('index vintage changed')
    f = index['filings']['recent']
    files = sorted(index['filings']['files'],key=lambda rec:rec['filingTo'],reverse=True)
    for item in files[:2]:
        if min(f['filingDate']) <= '2025-12-01':
            break
        file = item['name']
        if not re.fullmatch(prefix+r'-submissions-\d+\.json',file):
            raise ValueError('unexpected shard name')
        row['repair'].append({})
        more = get(base+file,row['repair'][-1])
        if (len(more['filingDate']) != item['filingCount'] or
                min(more['filingDate']) != item['filingFrom'] or max(more['filingDate']) != item['filingTo']):
            raise ValueError('shard range/count mismatch')
        for k in ['accessionNumber','form','items','acceptanceDateTime','filingDate']:
            f[k].extend(more[k])
    row.update(a.extract(f,False),combined_first=min(f['filingDate']))
    del row['error']


if __name__ == '__main__':
    rows = json.loads(Path(sys.argv[1]).read_text())
    with open(sys.argv[2],'x') as stream:
        for name in ('JPM','BAC'):
            try:
                patch(name,rows[name])
            except (OSError,ValueError,KeyError,TypeError) as exc:
                rows[name]['error'] = str(exc)
                print(name,exc)
                if getattr(exc,'code',None) in (403,429):
                    break
        json.dump(rows,stream,indent=2)
