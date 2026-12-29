"""Public landing-page markers only. No return files, scripts, cookies or retries."""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
from urllib.request import build_opener, HTTPRedirectHandler

PAGES = {
    "JKP": ("https://jkpfactors.com/data", ["CC BY-NC 4.0","USD","Factor Returns"]),
    "JKP_MIGRATION": ("https://jkpfactors.com/release-notes", ["SAS/R","Python"]),
    "PKU": ("https://www.gsm.pku.edu.cn/finvc/info/1027/1147.htm",
            ["factors_monthly_2025.xlsx","HML-FF3","引用"]),
    "THU": ("https://xyfintech.pbcsf.tsinghua.edu.cn/info/1011/1112.htm",
            ["426","2019/10/30"]),
    "MINGSHI": ("https://en.mingshiim.com/database", ["CH-3","monthly","202610"])
}


class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = False
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script","style"):
            self.skip = True

    def handle_endtag(self, tag):
        if tag in ("script","style"):
            self.skip = False

    def handle_data(self,data):
        if not self.skip:
            self.text.append(data)


def classify(blob, markers):
    page = Visible()
    page.feed(blob.decode())
    text = re.sub(r"\s+"," "," ".join(page.text))
    return [m for m in markers if m in text]


def probe(key):
    url, markers = PAGES[key]
    result = {"url":url,"required":markers,"external_witness":False}
    try:
        with build_opener(Direct).open(url,timeout=6) as response:
            result["http"] = response.status
            if response.headers.get_content_type() != "text/html":
                raise ValueError("not HTML")
            raw = response.read(500001)
        if len(raw)>500000:
            raise ValueError("cap")
        result["sha256"] = sha256(raw).hexdigest()
        result["found"] = classify(raw,markers)
        result["all_markers"] = result["found"] == markers
    except Exception as exc:
        result.update(error=type(exc).__name__,status=getattr(exc,"code",None))
    result["observed_utc"] = datetime.now(timezone.utc).isoformat()
    return result


if __name__ == "__main__":
    print(json.dumps({k:probe(k) for k in PAGES},indent=2))
