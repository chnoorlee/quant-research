"""Pinned OSAP dictionary projection. Never request a portfolio or a performance column."""
import concurrent.futures
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REV = 'dd1054254c4501776432caa6d7ce5ecd9586f6a9'
URL = 'https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/'+REV+'/SignalDoc.parquet'
SIZE = 65672
ALLOWED = ['Acronym','Cat.Signal','Authors','Year','LongDescription','Journal',
           'Cat.Economic','SampleStartYear','SampleEndYear','Sign']
LOG = {}


def read_span(bounds):
    pins = json.loads((Path(__file__).resolve().parent/'metadata.json').read_text())['sha256_by_exclusive_span']
    if str(bounds) not in pins:
        raise ValueError('unapproved range')
    start,stop = bounds
    req = urllib.request.Request(URL,headers={'Range':f'bytes={start}-{stop-1}'})
    with urllib.request.urlopen(req,timeout=45) as res:
        if res.status!=206 or res.headers.get('Content-Range')!=f'bytes {start}-{stop-1}/{SIZE}':
            raise ValueError('exact partial response required')
        buf = res.read(stop-start)
        if len(buf)!=stop-start:
            raise ValueError('short span')
        LOG[str(bounds)] = hashlib.sha256(buf).hexdigest()
        if LOG[str(bounds)] != pins[str(bounds)]:
            raise ValueError('source drift')
        return buf


def project():
    import pyarrow as pa
    import pyarrow.parquet as pq
    buf = bytearray(SIZE)
    buf[:4] = b'PAR1'
    tail = read_span((SIZE-8,SIZE))
    if tail[4:]!=b'PAR1' or int.from_bytes(tail[:4],'little')!=5569:
        raise ValueError('unexpected footer')
    buf[-8:] = tail
    buf[-5577:-8] = read_span((SIZE-5577,SIZE-8))
    meta = pq.read_metadata(pa.BufferReader(buf))
    spans = []
    for i in range(meta.num_row_groups):
        group = meta.row_group(i)
        for j in range(group.num_columns):
            col = group.column(j)
            if col.path_in_schema in ALLOWED:
                start = col.dictionary_page_offset if col.has_dictionary_page else col.data_page_offset
                spans.append((start,start+col.total_compressed_size))
    if len(spans)!=len(ALLOWED)*meta.num_row_groups:
        raise ValueError('schema mismatch')
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for (start,stop),data in zip(spans,pool.map(read_span,spans)):
            buf[start:stop] = data
    rows = pq.ParquetFile(pa.BufferReader(buf)).read(columns=ALLOWED).to_pylist()
    return rows


def compact(rows):
    selected=sorted([v for v in rows if v['Cat.Signal']=='Predictor'],
                    key=lambda r:r['Acronym'].encode('ascii'))
    groups={}
    for r in selected:
        if max(r['Year'],r['SampleEndYear'])<=2007:
            key=' | '.join(str(r[k]) for k in ['Authors','Year','Journal'])
            groups.setdefault(key,[]).append(r['Acronym'])
    fields=['Acronym','Year','SampleEndYear','Sign']
    return [[row[k] for k in fields] for row in selected],groups


if __name__=='__main__':
    expected=json.loads((Path(__file__).resolve().parent/'metadata.json').read_text())
    if compact(project())!=(expected['metadata'],expected['bibliography_keys']):
        raise SystemExit('projection mismatch')
    print('Pinned bibliographic projection matched.')
