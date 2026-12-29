"""Check original accession index metadata without retaining document contents."""
import json
import re
from html.parser import HTMLParser
from datetime import datetime
from pathlib import Path
from collect import ISSUERS, read_public
from event_clock import NY, BEGIN, candidates, parse


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self,data):
        self.parts.append(data)


def verify(raw, row):
    doc = Visible()
    doc.feed(raw.decode('utf8','replace'))
    text = ' '.join(' '.join(doc.parts).split())
    hit = re.search(r'Accepted (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)',text)
    if not hit:
        raise ValueError('no archive acceptance')
    stamp = datetime.fromisoformat(hit[1]).replace(tzinfo=NY)
    return dict(accession=row[0] in text, form=bool(re.search(r'Form 8-K\b(?!/A)',text)),
                item=bool(re.search(r'Item 2\.03\b',text)),accepted_matches=stamp==parse(row[3]),
                filing_date=('Filing Date '+row[2]) in text)


def probe(rows):
    selected = [r for r in candidates(rows,ISSUERS)[0] if r[0]>=BEGIN][:5]
    results = {}
    for i,cik,acc,n,row in selected:
        meta = results[acc] = {}
        url = f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-","")}/{acc}-index.html'
        try:
            meta['checks'] = verify(read_public(url,meta),row)
        except (OSError,ValueError) as e:
            meta.update(error=str(e),status=getattr(e,'code',meta.get('status')))
            if meta['status'] in (401,403,429):
                break
    return results


if __name__ == '__main__':
    with open('archive.json','x') as handle:
        json.dump(probe(json.loads(Path('sec_facts.json').read_text())),handle,indent=2)
