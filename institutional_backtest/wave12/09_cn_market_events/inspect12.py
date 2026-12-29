"""Public filing audit, no body persistence. Not a securities data API."""
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from urllib.request import urlopen
from urllib.error import HTTPError

URLS = {
    "first": "https://static.cninfo.com.cn/finalpage/2024-12-13/1222004317.PDF",
    "result": "https://static.cninfo.com.cn/finalpage/2025-03-24/1222873304.PDF",
}


def features(body):
    s = re.sub(r"\s+", "", body)
    s = s.replace("（","(").replace("）",")")
    return dict(
        issuer="603337" in s,
        first_id="公告编号：2024-085" in s[:100],
        result_id="公告编号：2025-009" in s[:100],
        cites_first="2024-085" in s,
        cites_plan="2024-078" in s,
        first_heading="首次回购股份的公告" in s[:180],
        result_heading="回购实施结果" in s[:180],
        capital_reduction="减少注册资本" in s,
        positive_qty_verified=bool(re.search(r"111,?300股",s)),
        dec12_direct=bool(re.search("2024年12月12日.{0,6}首次披露",s)),
        dec13_direct=bool(re.search("2024年12月13日.{0,4}披露了首次回购",s)),
    )


def inspect(key, url):
    row = dict(key=key, url=url, checked=datetime.now(timezone.utc).isoformat())
    try:
        with urlopen(url, timeout=12) as r:
            raw = r.read(3000001)
            row["http"] = r.status
            if r.url != url or len(raw)>3000000:
                return dict(row, error="redirect_or_oversize")
        row["sha256"] = hashlib.sha256(raw).hexdigest()
        if not raw.startswith(b"%PDF"):
            return dict(row,error="not_pdf")
        data = subprocess.run(["pdftotext","-","-"],input=raw,check=True,
                              timeout=10,capture_output=True).stdout.decode()
        row["features"] = features(data)
    except HTTPError as e:
        row.update(http=e.code,error="http")
    except (OSError, subprocess.SubprocessError, UnicodeError) as e:
        row.update(error=type(e).__name__)
    return row


if __name__ == "__main__":
    records = []
    for name, url in URLS.items():
        records.append(inspect(name,url))
        if records[-1].get("http") in (401,403,429):
            break
    print(json.dumps(records,indent=2))
