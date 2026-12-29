"""Small fixed public availability audit. Raw responses stay in memory."""

import re
from decimal import Decimal
from zoneinfo import ZoneInfo
from statistics import mean

import hashlib
import json
import subprocess
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor

CN = "https://static.cninfo.com.cn/finalpage/"
DOCS = {
    "600519_2023": CN + "2024-04-03/1219506504.PDF",
    "600519_2024": CN + "2025-04-03/1222993909.PDF",
    "000858_2023": CN + "2024-04-29/1219873639.PDF",
    "000858_2024": "https://disc.static.szse.cn/download/disc/disk03/finalpage/2025-04-26/0df66351-d502-48f4-a96a-90c71d68287f.PDF",
}
PROBES = {
    "sse": "https://query.sse.com.cn/security/stock/queryCompanyBulletin.do?productId=600519&beginDate=2024-04-01&endDate=2024-04-05&isPagination=true&pageHelp.pageNo=1&pageHelp.pageSize=30",
    "szse": "https://www.szse.cn/api/disc/announcement/annList",
}

for event, link in DOCS.items():
    PROBES["meta_" + event] = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
    code, year = event.split("_")
    symbol = ("sh" if code == "600519" else "sz") + code
    y = int(year) + 1
    PROBES["alt_" + event] = (
        f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},day,{y}-04-01,{y}-05-31,60,"
    )

PROBES["second_000858_2024"] = PROBES["meta_000858_2024"]


def fetch(key):
    url = {**DOCS, **PROBES}[key]
    req = urllib.request.Request(url)
    if key == "szse":
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(
            dict(
                stock=["000858"],
                seDate=["2025-04-25", "2025-04-27"],
                pageSize=30,
                pageNum=1,
            )
        ).encode()
    if key.startswith(("meta_", "second_")):
        _, code, year = key.split("_")
        sh = code == "600519"
        stock = "600519,gssh0600519" if sh else "000858,gssz0000858"
        y = int(year) + 1
        dates = f"{y}-04-01~{y}-04-05" if sh else f"{y}-04-25~{y}-04-30"
        if not sh and year == "2024":
            dates = "2025-04-26~2025-04-26"
        req.data = urllib.parse.urlencode(
            dict(
                pageNum=2 if key.startswith("second_") else 1,
                pageSize=30,
                column="sse" if sh else "szse",
                tabName="fulltext",
                stock=stock,
                seDate=dates,
            )
        ).encode()
    row = dict(
        key=key,
        url=url,
        utc=datetime.now(timezone.utc).isoformat(),
        method=req.get_method(),
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            buf = r.read(5000001)
            row.update(
                status=r.status, sha256=hashlib.sha256(buf).hexdigest(), size=len(buf)
            )
            if len(buf) > 5000000:
                row["error"] = "truncated"
                return row, ""
            if buf.startswith(b"%PDF"):
                body = subprocess.run(
                    ["pdftotext", "-layout", "-", "-"],
                    input=buf,
                    capture_output=True,
                    check=True,
                ).stdout.decode()
                return row, body
            row["content_type"] = r.headers.get_content_type()
            return row, buf.decode(errors="replace")
    except OSError as e:
        row.update(error=str(e), status=getattr(e, "code", None))
        return row, ""


SH = ZoneInfo("Asia/Shanghai")
PROBES["crosscheck"] = CN + "2025-04-26/1223311582.PDF"
IDS = {k: v.split("/")[-1].split(".")[0] for k, v in DOCS.items()}
IDS["000858_2024"] = "1223311582"


def parse(key, body):
    code, year = key.split("_")
    compact = "".join(body.split())
    if not (
        code in compact[:300]
        and re.search(year + "年年?度报告摘要", compact[:300])
        and "单位：元" in compact
    ):
        raise ValueError("identity or unit")
    table = compact.split("单位：元", 1)[1].split("加权平均净资", 1)[0]
    header, rows = table.split("营业收入", 1)
    if year + "年" not in header or str(int(year) - 1) + "年" not in header:
        raise ValueError("annual columns")
    profit, rest = rows.split("归属于上市公司", 2)[1:]
    cash = rest.split("经营活动产生", 1)[1].split("基本每股收益")[0].split("单位：")[0]
    money = r"\d{1,3}(?:,\d{3})+\.\d{2}"

    def values(row, label):
        if label not in re.sub(r"[^一-龥]", "", row) or re.search(
            "[-−(（]" + money, row
        ):
            raise ValueError("row label or unsupported negative")
        return [Decimal(v.replace(",", "")) for v in re.findall(money, row)]

    p = values(profit, "股东的净利润")
    c = values(cash, "现金流量净额")
    prior = 1
    if year == "2023":
        if not ("调整前" in header and "调整后" in header):
            raise ValueError("missing restatement columns")
        prior += int(header.index("调整前") < header.index("调整后"))
    if len(p) != (5 if year == "2023" else 3) or len(c) != len(p):
        raise ValueError("unexpected table layout")
    return p[0], p[prior], c[0]


def qualifies(profit, prior, cash):
    return cash >= profit > prior > 0


def summarize(row, body):
    key = row["key"]
    if not body:
        return None
    if key in DOCS or key == "crosscheck":
        return parse("000858_2024" if key == "crosscheck" else key, body)
    if key == "sse":
        row["success_flag"] = '"success":"true"' in body
        return
    obj = json.loads(body)
    if key.startswith(("meta_", "second_")):
        event = key.split("_", 1)[1]
        code, year = event.split("_")
        matches = [
            a
            for a in obj["announcements"]
            if a["secCode"] == code
            and year + "年年度报告摘要" in a["announcementTitle"]
        ]
        row["matches"] = len(matches)
        row["page_count"] = len(obj["announcements"])
        row["query_count"] = obj["totalAnnouncement"]
        if len(matches) == 1 and matches[0]["announcementId"] == IDS[event]:
            a = matches[0]
            dt = datetime.fromtimestamp(a["announcementTime"] / 1000, SH)
            row.update(
                id=IDS[event],
                date=dt.date().isoformat(),
                midnight=dt.time() == datetime.min.time(),
                storage_absent=a["storageTime"] is None,
            )
    elif key.startswith("alt_"):
        sym = key.split("_")[1]
        data = obj["data"][("sh" if sym == "600519" else "sz") + sym]["day"]
        row["bars"] = len(data)
        row["positive_opens"] = sum(float(bar[1]) > 0 for bar in data)


def audit():
    sources, sample = {}, {}
    with ThreadPoolExecutor(3) as pool:
        for row, body in pool.map(fetch, [*DOCS, *PROBES]):
            key = row["key"]
            sources[key] = row
            try:
                result = summarize(row, body)
                if result:
                    sample[key] = result
            except (ValueError, KeyError, IndexError, TypeError) as e:
                row["parse_error"] = str(e)[:80] if key in DOCS else type(e).__name__
    cross = sample.pop("crosscheck", None)
    out = dict(
        sources=sources,
        parsed=len(sample),
        matched_dates=sum("date" in sources["meta_" + k] for k in DOCS),
        crosscheck_matches=cross is not None and sample.get("000858_2024") == cross,
        verified_first_release=0,
        executable_events=0,
        status="BLOCKED_PIT",
        performance=None,
    )
    if len(sample) == 4:
        out.update(
            profit_growing=sum(p > q > 0 for p, q, c in sample.values()),
            qualifying=sum(qualifies(*x) for x in sample.values()),
            mean_cash_to_profit=round(
                float(mean(c / p for p, q, c in sample.values())), 5
            ),
        )
    return out


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
