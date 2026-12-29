"""Academic summaries only. Do not log raw publisher data."""
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import urllib.request
import urllib.error
import zipfile
import numpy as np

BASE='https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/Historical_Archives/'
FILE='ftp/F-F_Research_Data_5_Factors_2x3_CSV.zip'


def read_archive(body,year):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        files=[entry for entry in z.infolist() if entry.filename.lower().endswith('.csv')]
        if len(files)!=1 or files[0].file_size>5000000:
            raise ValueError('container')
        rows=csv.reader(io.StringIO(z.read(files[0]).decode('latin1')))
    header=False
    finished=False
    dates=[]
    values=[]
    for row in rows:
        line=[x.strip() for x in row]
        if finished:
            if line and re.fullmatch('[0-9]{6}',line[0]):
                raise ValueError('extra monthly data')
            continue
        if line==['','Mkt-RF','SMB','HML','RMW','CMA','RF']:
            header=True
            continue
        if not header:
            continue
        if not line or not line[0]:
            if dates:
                finished=True
            continue
        if len(line)!=7 or not re.fullmatch('[0-9]{6}',line[0]):
            raise ValueError('row')
        dates.append(int(line[0]))
        try:
            values.append([float(x) for x in line[1:]])
        except ValueError:
            raise ValueError('nonnumeric observation') from None
    expected=[100*y+m for y in range(1963,year+1) for m in range(1,13)
              if 196307<=100*y+m<=100*year+7]
    if dates!=expected:
        raise ValueError('calendar')
    arr=np.asarray(values)
    if not np.isfinite(arr).all() or (np.abs(arr)>=99.99).any():
        raise ValueError('invalid return')
    return np.asarray(dates),arr[:,:5]/100


def acquire(year,log):
    url=BASE+f'08%20{year}%20Update/'+FILE
    info=dict(year=year,url=url,utc=datetime.now(timezone.utc).isoformat())
    log.append(info)
    try:
        with urllib.request.urlopen(url,timeout=25) as response:
            body=response.read(5000001)
            info.update(status=response.status,sha256=sha256(body).hexdigest(),
                        size=len(body),modified=response.headers.get('Last-Modified'))
        if len(body)>5000000:
            raise ValueError('size')
        dates,arr=read_archive(body,year)
        info['months']=len(dates)
        return dates,arr
    except urllib.error.HTTPError as ex:
        info['status']=ex.code
    except (ValueError,ArithmeticError,zipfile.BadZipFile,OSError,csv.Error) as ex:
        info['error']=type(ex).__name__
        if str(ex) in ('container','row','calendar','invalid return','size'):
            info['reason']=str(ex)
    return None


if __name__=='__main__':
    log=[]
    for year in (2025,2024):
        acquire(year,log)
        if log[-1].get('status') in (401,403,429):
            break
    print(json.dumps(log,indent=2))
