"""HTTP byte ranges for footer schema and whitelisted bibliography only."""
import urllib.request as req
import io
import pyarrow.parquet as pq
URL='https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/Data-Release-2026.10/SignalDoc.parquet'
SIZE=65672
def chunk(start,end):
 with req.urlopen(req.Request(URL,headers={'Range':f'bytes={start}-{end}'}),timeout=40) as r:
  if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {start}-{end}/{SIZE}':
   raise ValueError('no safe projection')
  data=r.read(end-start+1)
  if len(data)!=end-start+1: raise ValueError('short')
  return data
import json, hashlib, time
from pathlib import Path
PINS=json.loads(Path(__file__).with_name("ranges.json").read_text())
FIELDS=['Acronym','Cat.Signal','Authors','Year','SampleEndYear']
def project():
 buf=bytearray(SIZE)
 buf[:4]=b'PAR1'
 ranges={}
 def add(left,right):
  key=f"{left}-{right}"
  if key not in PINS: raise ValueError("range not approved")
  data=chunk(left,right)
  if hashlib.sha256(data).hexdigest()!=PINS[key]:raise ValueError("projection drift")
  ranges[f'{left}-{right}']=hashlib.sha256(data).hexdigest()
  buf[left:right+1]=data
 add(SIZE-5577,SIZE-1)
 m=pq.read_metadata(io.BytesIO(buf))
 if m.num_rows!=331 or m.num_row_groups!=1:raise ValueError('drift')
 for name in FIELDS:
  c=m.row_group(0).column(m.schema.names.index(name))
  left=c.dictionary_page_offset or c.data_page_offset
  time.sleep(1)
  add(left,left+c.total_compressed_size-1)
 return pq.ParquetFile(io.BytesIO(buf)).read(columns=FIELDS).to_pylist(),ranges
if __name__=='__main__':
 rows,ranges=project()
 from collections import Counter
 print(Counter(r['Cat.Signal'] for r in rows))
 from review_a import verify_source
 verify_source(rows)
 print("Matched pinned catalogue")
