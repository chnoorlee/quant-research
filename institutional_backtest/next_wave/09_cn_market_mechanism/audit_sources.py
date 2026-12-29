"""Small historical availability audit. Never save or emit underlying records."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from urllib.request import urlopen
from urllib.error import HTTPError

ROOT = "https://static.sse.com.cn/disclosure/listedinfo/announcement/c/new/"
SOURCES = [
    ROOT + "2024-12-02/600327_20241202_Y83R.pdf",
    ROOT + "2024-12-25/603777_20241225_I8C2.pdf",
    ROOT + "2024-11-30/600628_20241130_6P00.pdf",
    "https://tushare.pro/document/2?doc_id=353",
    "https://tushare.pro/document/2?doc_id=183",
]


def inspect(url):
    record = dict(url=url, utc=datetime.now(timezone.utc).isoformat(),
                  license="Public reading only assumed; no redistribution of source")
    try:
        with urlopen(url, timeout=12) as response:
            raw = response.read(4000001)
            record.update(status=response.status, resolved=response.url)
        if len(raw) > 4000000:
            return dict(record, error="size cap")
        record.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
        if raw.startswith(b"%PDF"):
            content = subprocess.run(["pdftotext", "-", "-"], input=raw,
                                     capture_output=True, check=True, timeout=6)
            body = "".join(content.stdout.decode().split())
            record.update(pdf=True, limit_mention="涨停" in body,
                          explicit_close="涨停价收盘" in body,
                          auction_mention="集合竞价" in body)
        else:
            body = raw.decode(errors="replace")
            record.update(pdf=False, field_mentions=[k for k in (
                "stk_auction", "stk_limit", "up_limit", "down_limit",
                "积分", "vol", "price", "开盘集合竞价") if k in body])
    except HTTPError as exc:
        record.update(status=exc.code, error="HTTPError")
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        record.update(error=type(exc).__name__)
    return record


if __name__ == "__main__":
    print(json.dumps([inspect(url) for url in SOURCES], ensure_ascii=False, indent=2))
