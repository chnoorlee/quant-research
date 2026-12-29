"""Separate historical page comparison. No raw rows retained."""
import json
import re
from decimal import Decimal
from pathlib import Path
from fetch09 import fetch, daily, WINDOWS


def sina(raw, dates):
    text = raw.decode("gb18030", errors="replace")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", text, re.I | re.S)
    out = {}
    for row in rows:
        cells = [re.sub("<[^>]+>", "", value).strip() for value in
                 re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)]
        if not cells or cells[0] not in dates:
            continue
        if cells[0] in out:
            raise ValueError("duplicate")
        values = [Decimal(cells[i])*100 for i in (1, 3)]
        if not all(v.is_finite() and v > 0 and v == int(v) for v in values):
            raise ValueError("price")
        out[cells[0]] = tuple(map(int, values))
    return out


def compare():
    baseline = json.loads(Path(__file__).with_name("evidence.json").read_text())
    previous = {r["key"]: r for r in baseline["records"]}
    records, checks = [], {}
    denied = set()
    for code, ds in WINDOWS.items():
        inputs = {}
        for src, url in (("sina", f"https://money.finance.sina.com.cn/corp/go.php/vMS_MarketHistory/stockid/{code}.phtml?year=2024&jidu=4"),
                         ("qq", previous["qq"+code]["url"])):
            if src in denied:
                records.append(dict(key=src+code, error="stopped_after_denial"))
                continue
            rec, raw = fetch(src+code, url)
            records.append(rec)
            if rec.get("http") in (401,403,429):
                denied.add(src)
            if raw:
                try:
                    if src == "qq":
                        rec["same_bytes"] = rec["sha256"] == previous["qq"+code]["sha256"]
                    inputs[src] = sina(raw, ds) if src == "sina" else daily(src, code, ds, raw)
                    rec["dates"] = sorted(inputs[src])
                except (ValueError, KeyError, TypeError, IndexError, ArithmeticError) as e:
                    rec["error"] = type(e).__name__
        checks[code] = {d: ("missing" if not all(d in inputs.get(k,{}) for k in ("qq","sina"))
                            else "agree" if inputs["qq"][d] == inputs["sina"][d] else "conflict")
                        for d in ds}
    return dict(records=records, checks=checks)


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
