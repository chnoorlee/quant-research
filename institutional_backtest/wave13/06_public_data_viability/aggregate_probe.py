"""Explicit opt-in check. CC BY 4.0 portfolio aggregates only. No stock-level path."""
from datetime import datetime,timezone,date
from hashlib import sha256
import json
from urllib.request import build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlsplit

URL=('https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/'
     'Data-Release-2026.10/Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet')


class Restricted(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if (u.scheme!='https' or u.username or u.password or u.port or
                not (u.hostname=='huggingface.co' or u.hostname.endswith('.hf.co'))):
            return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def inspect_panel(raw):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    if not (raw.startswith(b'PAR1') and raw.endswith(b'PAR1') and len(raw)<=5_000_000):
        return {'status':'bad_container'}
    panel=pq.read_table(pa.BufferReader(raw),use_threads=False)
    if panel.num_rows<120 or panel.num_columns<3 or len(set(panel.column_names))!=panel.num_columns:
        return {'status':'invalid_dimensions'}
    if 'date' not in panel.column_names:
        return {'status':'no_date'}
    dates=panel['date'].to_pylist()
    if not all(isinstance(d,date) for d in dates):
        return {'status':'invalid_dates'}
    months=[12*d.year+d.month for d in dates]
    gaps=sum(b-a!=1 for a,b in zip(months,months[1:]))
    missing=nonfinite=empty=0
    for k in panel.column_names:
        if k=='date':
            continue
        col=panel[k]
        if not (pa.types.is_floating(col.type) or pa.types.is_integer(col.type)):
            return {'status':'invalid_type'}
        missing+=col.null_count
        empty+=int(col.null_count==len(col))
        nonfinite+=pc.sum(pc.invert(pc.is_finite(col))).as_py() or 0
    return dict(status='metadata_only' if not (gaps or nonfinite or empty) else 'quality_block',
                rows=len(dates),series=panel.num_columns-1,null_cells=missing,
                nonfinite=nonfinite,empty_series=empty,month_breaks=gaps,
                first=dates[0].isoformat(),last=dates[-1].isoformat())


def probe():
    out=dict(source=URL)
    try:
        with build_opener(Restricted()).open(URL,timeout=20) as f:
            out['http']=f.status
            raw=f.read(5_000_001)
            out.update(bytes_read=len(raw),sha256_read=sha256(raw).hexdigest())
            out.update(inspect_panel(raw) if f.status==200 else {'status':'not_complete'})
    except HTTPError as exc:
        out.update(http=exc.code,status='http_block')
    except Exception as exc:
        out.update(status='blocked',error=type(exc).__name__)
    out['observed_host_utc']=datetime.now(timezone.utc).isoformat()
    return out


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--fetch-public-aggregate',action='store_true',required=True)
    parser.parse_args()
    result=probe()
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['status']=='metadata_only' else 2)
