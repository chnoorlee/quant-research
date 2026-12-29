"""Bounded public metadata audit. No raw filings written to disk."""

import hashlib, json, re, subprocess, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

SH = ZoneInfo("Asia/Shanghai")
CODES = "600519 000858 600809 603369 000568 002304".split()
API = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
STATIC = "https://static.cninfo.com.cn/"
LOG = {}


def fetch(tag, url, params=None):
    row = LOG[tag] = dict(
        url=url, params=params, utc=datetime.now(timezone.utc).isoformat()
    )
    try:
        data = urllib.parse.urlencode(params).encode() if params else None
        with urllib.request.urlopen(url, data, timeout=20) as response:
            buf = response.read(8000001)
            row.update(
                status=response.status,
                size=len(buf),
                sha256=hashlib.sha256(buf).hexdigest(),
                modified=response.headers.get("Last-Modified"),
            )
            if len(buf) > 8000000:
                raise ValueError("too large")
            return buf
    except OSError as e:
        row.update(error=type(e).__name__, status=getattr(e, "code", None))
        raise


def catalog(code):
    rows = []
    ids = set()
    total = None
    for page in range(1, 4):
        tag = f"{code}_{page}"
        sh = code.startswith("6")
        params = dict(
            pageNum=page,
            pageSize=30,
            column="sse" if sh else "szse",
            tabName="fulltext",
            stock=code + "," + ORG[code],
            seDate="2024-01-01~2025-12-31",
            searchkey="年度报告",
        )
        try:
            obj = json.loads(fetch(tag, API, params))
            if total is None:
                total = obj["totalAnnouncement"]
            if total != obj["totalAnnouncement"]:
                return rows, "TOTAL_CHANGED"
            for a in obj["announcements"]:
                if a["secCode"] != code or a["announcementId"] in ids:
                    return rows, "PAGE_CONFLICT"
                ids.add(a["announcementId"])
                dt = datetime.fromtimestamp(a["announcementTime"] / 1000, SH)
                title = re.sub(r"\s|<[^>]+>", "", a["announcementTitle"])
                rows.append(
                    dict(
                        id=a["announcementId"],
                        stamp=dt.isoformat(),
                        storage=a.get("storageTime"),
                        path=a["adjunctUrl"],
                        title=title,
                    )
                )
            if len(rows) == total:
                return rows, None
        except (OSError, ValueError, KeyError, TypeError) as e:
            return rows, type(e).__name__
    return rows, "TRUNCATED"


def load_org():
    obj = json.loads(
        fetch("issuers", "https://www.cninfo.com.cn/new/data/szse_stock.json")
    )
    return {x["code"]: x["orgId"] for x in obj["stockList"] if x["code"] in CODES}


def select(rows, year):
    annual = [r for r in rows if re.search(str(year) + r"年年?度报告", r["title"])]
    rev = [
        r["id"]
        for r in annual
        if re.search("更正|修订|更新|取消|补充|撤回", r["title"])
    ]
    summaries = [r for r in annual if r["title"].endswith("年度报告摘要")]
    return summaries, rev, [r["id"] for r in annual]


def check(args):
    code, year, rows, error = args
    key = f"{code}_{year}"
    matches, rev, links = select(rows, year)
    issues = [error] if error else []
    out = dict(key=key, observed=len(rows), related=links, revisions=rev, issues=issues)
    if rev:
        issues.append("REVISION")
    if len(matches) != 1:
        issues.append("NONUNIQUE_OR_MISSING")
        return out
    a = matches[0]
    out.update(id=a["id"], stamp=a["stamp"], storage_missing=a["storage"] is None)
    path = a["path"]
    if (
        not re.fullmatch(r"finalpage/\d{4}-\d\d-\d\d/\d+\.PDF", path, re.I)
        or path.split("/")[2].split(".")[0] != a["id"]
        or path.split("/")[1] != a["stamp"][:10]
    ):
        issues.append("PATH_MISMATCH")
        return out
    try:
        buf = fetch(key, STATIC + path)
        body = subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=buf,
            capture_output=True,
            check=True,
            timeout=10,
        ).stdout.decode()
        head = "".join(body.split())[:450]
        out["identity"] = code in head and bool(
            re.search(str(year) + r"年年?度报告摘要", head)
        )
        if not out["identity"]:
            issues.append("IDENTITY")
        out["sha256"] = LOG[key]["sha256"]
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        issues.append(type(exc).__name__)
    return out


def collect():
    global ORG
    try:
        ORG = load_org()
    except (OSError, ValueError, KeyError):
        ORG = {}
    with ThreadPoolExecutor(3) as pool:
        cats = list(pool.map(catalog, CODES))
        jobs = [(c, y, *cat) for c, cat in zip(CODES, cats) for y in (2023, 2024)]
        records = list(pool.map(check, jobs))
    return dict(events=records, inputs=LOG)


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2, sort_keys=True))
