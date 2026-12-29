import hashlib
import json
from decimal import Decimal
from pathlib import Path
from fetch09 import WINDOWS, fetch, daily


def parse(raw, ds):
    obj, = json.loads(raw)
    if obj["status"] != 0:
        raise ValueError("vendor_error")
    out = {}
    for row in obj["hq"]:
        d = row[0]
        if d not in ds:
            continue
        values = [Decimal(x)*100 for x in row[1:3]]
        if d in out or len(values) != 2 or not all(v.is_finite() and v > 0 and int(v)==v for v in values):
            raise ValueError("invalid")
        out[d] = tuple(map(int, values))
    return out


def run():
    prev = json.loads(Path(__file__).with_name("evidence.json").read_text())
    urls = {x["key"]:x["url"] for x in prev["records"]}
    records, checks, stopped = [], {}, set()
    for code, ds in WINDOWS.items():
        data = {}
        url = ("https://q.stock.sohu.com/hisHq?code=cn_"+code+"&start="+ds[0].replace("-","")
               +"&end="+ds[-1].replace("-","")+"&stat=0&order=D&period=d&rt=json")
        for key, src in (("qq",urls["qq"+code]),("sohu",url),("qq2",urls["qq"+code])):
            vendor = key.rstrip("2")
            if vendor in stopped:
                records.append(dict(key=key+code,error="stopped_after_denial"))
                continue
            rec, raw = fetch(key+code, src)
            records.append(rec)
            if rec.get("http") in (401,403,429):
                stopped.add(vendor)
            if raw:
                try:
                    rows = parse(raw,ds) if key=="sohu" else daily("qq",code,ds,raw)
                    rec["dates"] = sorted(rows)
                    if rec["dates"] == ds:
                        rec["normalized_sha256"] = hashlib.sha256(json.dumps([code,rows],sort_keys=True).encode()).hexdigest()
                    data[key] = rows
                except (ValueError,ArithmeticError,TypeError,IndexError,KeyError) as exc:
                    rec["error"] = type(exc).__name__
        checks[code] = {k:[("missing" if d not in data.get(k,{}) or d not in data.get("qq",{})
                            else "agree" if data[k][d]==data["qq"][d] else "conflict")
                           for d in ds] for k in ("qq2","sohu")}
    return dict(records=records,checks=checks)


if __name__ == "__main__":
    print(json.dumps(run(),indent=2))
