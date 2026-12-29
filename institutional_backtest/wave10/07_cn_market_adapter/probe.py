"""Fixed small public disclosure check. Never cache source files."""
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from urllib.request import urlopen

ROOT = "https://static.cninfo.com.cn/finalpage/"
URLS = {
    "prior601211": ROOT+"2024-10-01/1221330738.PDF",
    "prior600837": ROOT+"2024-09-24/1221275506.PDF",
    "calendar":"https://www.sse.com.cn/disclosure/announcement/general/c/c_20240919_10762012.shtml",
    "601211": ROOT+"2024-10-10/1221356683.PDF",
    "600837": ROOT+"2024-10-15/1221395780.pdf",
}


def fetch(key, url):
    out = dict(url=url, utc=datetime.now(timezone.utc).isoformat())
    try:
        with urlopen(url, timeout=12) as r:
            b = r.read(2000001)
        if len(b) > 2000000:
            raise ValueError("size cap")
        out.update(sha256=hashlib.sha256(b).hexdigest(), size=len(b))
        if key == "calendar":
            s = b.decode()
        else:
            if not b.startswith(b"%PDF"):
                raise ValueError("not PDF")
            s = subprocess.run(["pdftotext","-","-"], input=b, capture_output=True,
                               check=True, timeout=6).stdout.decode()
        s = re.sub(r"\s+", "", s)
        if key == "calendar":
            ok = "10月8日（星期二）起照常开市" in s and "10月7日" in s
        elif key.startswith("prior"):
            ok = key[-6:] in s and "继续停牌" in s and "2024年9月6日" in s
        else:
            ok = (key in s and "自2024年9月6日（星期五）开市起停牌" in s
                  and bool(re.search("2024年10月10日（星期四）开市时?起复牌", s)))
        out.update(matched=ok)
    except Exception as exc:
        out.update(error=str(exc))
    return out


if __name__ == "__main__":
    print(json.dumps({k:fetch(k,u) for k,u in URLS.items()}, indent=2))
