"""Project only documentation fields from pinned byte intervals."""
import sys
from pathlib import Path
import io, json, hashlib, time
HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]/'wave14/02_osap_metadata_review_a'
sys.path.insert(0,str(BASE))
from project_a import SIZE, chunk, FIELDS, PINS, pq
EXTRA={'LongDescription':(5788,9300),'Journal':(9392,9847),'Cat.Economic':(10441,11125)}


def get():
    buf=bytearray(SIZE)
    buf[:4]=b'PAR1'
    actual={}
    frozen=json.loads((HERE/'pins.json').read_text())
    def add(key):
        a,b=map(int,key.split('-'))
        if key not in frozen:
            raise ValueError('not pinned')
        data=chunk(a,b)
        actual[key]=hashlib.sha256(data).hexdigest()
        if actual[key]!=frozen[key]:
            raise ValueError('changed source')
        buf[a:b+1]=data
        time.sleep(1)
    add('60095-65671')
    schema=pq.read_metadata(io.BytesIO(buf))
    for col in FIELDS+list(EXTRA):
        c=schema.row_group(0).column(schema.schema.names.index(col))
        a=c.dictionary_page_offset or c.data_page_offset
        b=a+c.total_compressed_size-1
        key=f'{a}-{b}'
        if key not in PINS and EXTRA.get(col)!=(a,b):
            raise ValueError('unexpected range')
        add(key)
    rows=pq.ParquetFile(io.BytesIO(buf)).read(columns=FIELDS+list(EXTRA)).to_pylist()
    return actual,sorted([r for r in rows if r['Cat.Signal']=='Predictor'],key=lambda r:r['Acronym'])


if __name__=='__main__':
    pins,rows=get()
    from grouping16 import derive, read
    if derive(rows)!=read('metadata.json') or pins!=read('pins.json'):
        raise ValueError('mismatch')
    print('Verified metadata cells for',len(rows),'predictors')
