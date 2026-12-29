"""Post-audit source cross-check. Never updates delay scores."""
import json
import urllib.request
import urllib.error
import time
import re
import sys
from datetime import datetime,timezone
from collections import Counter
from pathlib import Path
from hashlib import sha256
from delay import verify, archive, select, read_index, CLOSE, OLD, day


def probe(records):
    log=[]
    for cik,stamp,acc in records[:3]:
        url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-","")}/{acc}.txt'
        row=dict(url=url,utc=datetime.now(timezone.utc).isoformat())
        log.append(row)
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'chnoorlee quant-research https://github.com/chnoorlee/quant-research'})
            with urllib.request.urlopen(req,timeout=25) as f:
                prefix=f.read(65536)
                row.update(status=f.status,prefix_bytes=len(prefix),sha256=sha256(prefix).hexdigest())
                header,sep,_=prefix.partition(b'</SEC-HEADER>')
                if sep:
                    text=header.decode('latin1')
                    row.update(period_june=bool(re.search(r'CONFORMED PERIOD OF REPORT:\s*20160630',text)),
                               acceptance=bool(re.search(r'<ACCEPTANCE-DATETIME>\d{14}',text)),
                               filing_match=bool(re.search(r'FILED AS OF DATE:\s*'+stamp.strftime('%Y%m%d'),text)),
                               accession_match=acc in text)
        except urllib.error.HTTPError as ex:
            row['status']=ex.code
            if ex.code in (401,403,429):
                break
        except OSError as ex:
            row['error']=type(ex).__name__
        time.sleep(3)
    return log


def inspect(root):
    paths=verify(root)
    reports=[]
    candidates=[]
    for y in (2016,2017,2021,2022):
        rows=archive(paths[f'{y}q3.zip'])
        structured={(k,day(r['filed']),r['adsh']) for k,rs in rows.items() for r in rs if r['form']=='10-K'}
        indexed={(k,dt,acc) for k,form,dt,acc in read_index(paths[f'{y}q3.idx']) if form=='10-K'}
        absent=indexed-structured
        counts=Counter(d for _,d,_ in absent)
        days={d for _,d,_ in structured}
        reports.append(dict(year=y,indexed=len(indexed),matched=len(indexed & structured),
                            index_only=len(absent),structured_only=len(structured-indexed),
                            index_only_dates=len(counts),fully_missing_dates=len(set(counts)-days),
                            on_fully_missing_dates=sum(n for d,n in counts.items() if d not in days)))
        if y==2016:
            current=archive(paths['2017q3.zip'])
            ids={k for k,rs in current.items() if k not in OLD and any(
                 r['form']=='10-K' and r['fp']=='FY' and r['period']=='20170630' for r in rs)}
            missing={k for k in ids if select(rows.get(k,[]),2016,CLOSE[2017])[0]=='missing'}
            candidates=sorted((k,d,a) for k,d,a in absent if k in missing)
    return reports,candidates


if __name__=='__main__':
    reports,records=inspect(Path(sys.argv[1]))
    if '--probe' in sys.argv:
        with Path('header_checks.json').open('x') as f:
            json.dump(probe(records),f,indent=2)
    print(json.dumps(reports,indent=2))
