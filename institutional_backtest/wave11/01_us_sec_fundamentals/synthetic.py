"""Artificial examples only. No source data."""
from pathlib import Path
import csv
import sys

def make(path):
    path.mkdir(mode=0o700)
    import hashlib
    proof = b'fictional reconciliation only'
    h = hashlib.sha256(proof).hexdigest()
    (path/'proofs').mkdir()
    (path/'proofs'/h).write_bytes(proof)
    t='2020-02-10T13:30:00Z'
    for name,lines in {
        'market':['permno permco asof tape ret','999991 999992 2020-03-31 CIZ -0.2'],
        'events':['permno asof kind dlret proof',f'999991 2020-03-31 CASH  {h}'],
        'links':['permno permco gvkey start end linktype linkprim known proof',
                 f'999991 999992 009999 2019-01-01  LC P {t} {h}'],
        'facts':['gvkey period accession version form filed accepted known usd_cfo usd_ni usd_assets proof',
                 f'009999 2019-12-31 9999999999-20-000001 ORIGINAL 10-K 2020-02-10 {t} {t} 8 6 20 {h}']
    }.items():
        with (path/(name+'.csv')).open('w',newline='') as f:
            csv.writer(f).writerows(line.split(' ') for line in lines)

if __name__=='__main__':
    make(Path(sys.argv[1]))
