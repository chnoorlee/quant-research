"""Check four fixed public policy/rule pages only. Never query securities."""
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from urllib.request import build_opener, HTTPRedirectHandler

URLS = {
    "sse": "https://www.sse.com.cn/home/legal/",
    "szse": "https://www.szse.cn/application/laws/index.html",
    "cninfo": "https://www.cninfo.com.cn/new/commonUrl?url=data%2Fperson-stock-data-tables",
    "sz_rule": "https://docs.static.szse.cn/www/lawrules/rule/allrules/bussiness/W020250327585488391328.pdf",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def check(key, url):
    row = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
    try:
        with build_opener(NoRedirect).open(url, timeout=12) as stream:
            body = stream.read(3000001)
            row.update(status=stream.status, bytes_read=len(body))
        if len(body) > 3000000:
            raise ValueError("size")
        row["sha256"] = hashlib.sha256(body).hexdigest()
        if key == "sz_rule":
            body = subprocess.run(["pdftotext", "-", "-"], input=body,
                                  capture_output=True, check=True, timeout=10).stdout
        text = re.sub(r"<[^>]*>|\s", "", body.decode("utf-8", errors="replace"))
        row["noncommercial_download_phrase"] = "非商业目的浏览、下载" in text
        row["result_notice_phrase"] = "回购结果暨股份变动公告" in text
        row["disclaimer_phrase"] = "免责声明" in text
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        row.update(error=type(exc).__name__, status=getattr(exc, "code", None))
    return row


if __name__ == "__main__":
    print(json.dumps({k: check(k, u) for k, u in URLS.items()}, indent=2))
