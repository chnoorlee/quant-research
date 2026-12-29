"""Bounded public availability check. Never persist prices or response bodies."""
import json
import hashlib
import re
from datetime import datetime, timezone
from urllib.request import urlopen
from urllib.error import HTTPError
from decimal import Decimal

WINDOWS = {
    "600327": ["2024-11-29", "2024-12-02", "2024-12-03"],
    "600628": ["2024-11-27", "2024-11-28", "2024-11-29"],
    "603777": ["2024-12-24", "2024-12-25", "2024-12-26"]
}
DOCS = {
    "rules": "https://www.sse.com.cn/lawandrules/sselawsrules2025/repeal/rules/c/c_20250612_10824490.shtml",
    "calendar": "https://www.sse.com.cn/disclosure/announcement/general/c/c_20231226_5733939.shtml",
    "auction": "https://tushare.pro/document/2?doc_id=353",
    "bands": "https://tushare.pro/document/2?doc_id=183"
}


def fetch(key, url):
    rec = dict(key=key, url=url, utc=datetime.now(timezone.utc).isoformat())
    try:
        with urlopen(url, timeout=9) as r:
            raw = r.read(2000001)
            rec.update(http=r.status, final=r.url.split("?")[0])
        if len(raw) > 2000000:
            return dict(rec, error="size_cap"), None
        rec["sha256"] = hashlib.sha256(raw).hexdigest()
        return rec, raw
    except HTTPError as e:
        return dict(rec, error="HTTPError", http=e.code), None
    except OSError as e:
        return dict(rec, error=type(e).__name__), None


def daily(src, code, dates, raw):
    j = json.loads(raw)
    if src == "qq":
        rows = j["data"]["sh" + code]["day"]
        rows = [(x[0], x[1], x[2]) for x in rows]
    else:
        block = j["chart"]["result"][0]
        if block["meta"]["symbol"] != code + ".SS":
            raise ValueError("symbol")
        q = block["indicators"]["quote"][0]
        rows = [(datetime.fromtimestamp(t, timezone.utc).date().isoformat(), o, c)
                for t, o, c in zip(block["timestamp"], q["open"], q["close"], strict=True)]
    output = {}
    for day, op, cl in rows:
        if day not in dates:
            continue
        if day in output:
            raise ValueError("duplicate")
        prices = [Decimal(str(p))*100 for p in (op, cl)]
        if not all(p.is_finite() and p > 0 and abs(p-round(p)) < Decimal(".001") for p in prices):
            raise ValueError("price")
        output[day] = tuple(map(round, prices))
    return output


def collect():
    records, checks = [], {}
    for key, url in DOCS.items():
        rec, raw = fetch(key, url)
        if raw:
            body = re.sub(r"\s+", "", re.sub("<[^>]*>", "", raw.decode(errors="replace")))
            rec["mentions"] = [k for k in ("开盘集合竞价", "集合竞价不能产生开盘价", "连续竞价",
                "2024年部分节假日", "stk_auction_o", "单独开通权限", "stk_limit", "2000积分",
                "3.5.2", "4.1.2", "高于该价格", "9:25", "9：25") if k in body]
        records.append(rec)
    denied = set()
    for code, ds in WINDOWS.items():
        a, b = [int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()) for d in (ds[0], ds[-1])]
        urls = {"qq": f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh{code},day,{ds[0]},{ds[-1]},10,",
                "yahoo": f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.SS?period1={a}&period2={b+86400}&interval=1d"}
        data = {}
        for src, url in urls.items():
            if src in denied:
                records.append(dict(key=src+code, url=url, error="stopped_after_denial"))
                continue
            rec, raw = fetch(src+code, url)
            if rec.get("http") in (401, 403, 429):
                denied.add(src)
            if raw:
                try:
                    data[src] = daily(src, code, ds, raw)
                    rec["dates"] = sorted(data[src])
                except (KeyError, TypeError, IndexError, ValueError, ArithmeticError) as e:
                    rec["error"] = type(e).__name__
            records.append(rec)
        checks[code] = dict(expected=ds, daily_union=sorted(set().union(*data.values())),
                            matching=[d for d in ds if d in data.get("qq", {}) and
                                      data["qq"][d] == data.get("yahoo", {}).get(d)])
    return dict(records=records, checks=checks)


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
