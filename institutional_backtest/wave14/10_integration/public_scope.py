"""Optional metadata-only probe of source pages. Never requests any data object."""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from urllib.parse import urlsplit
import subprocess

URLS = ("https://www.openassetpricing.com/data/",
        "https://www.openassetpricing.com/code/",
        "https://huggingface.co/datasets/OpenSourceAP/CrossSection/tree/Data-Release-2026.10")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.destinations = set()

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href") or ""
        parsed = urlsplit(href)
        if parsed.scheme == "https" and parsed.hostname in (
                "huggingface.co", "creativecommons.org", "github.com"):
            if parsed.path.startswith(("/datasets/OpenSourceAP/CrossSection", "/licenses/by/4.0",
                                       "/OpenSourceAP/")):
                self.destinations.add(parsed.hostname+parsed.path)


def probe():
    output = []
    for url in URLS:
        start = datetime.now(timezone.utc).isoformat()
        result = subprocess.run(["curl","-q","-sS","--max-time","20","--max-filesize","2000000",
                                 "-w","\\n%{http_code}",url], capture_output=True, timeout=25)
        data, _, code = result.stdout.rpartition(b"\n")
        row = dict(url=url,start=start,end=datetime.now(timezone.utc).isoformat(),
                   http=code.decode("ascii"),exit=result.returncode)
        output.append(row)
        if result.returncode or code != b"200":
            break
        doc = data.decode("utf-8", errors="replace")
        parser = Links()
        parser.feed(doc)
        row.update(sha256=sha256(data).hexdigest(),links=sorted(parser.destinations),
                   tagged_release="2026.10" in doc, license_marker="cc-by-4.0" in doc.lower(),
                   publisher_reference="OpenSourceAP/CrossSection" in doc)
    return dict(scope="HTML reference metadata only",receipts=output,
                upstream_cleared=False, return_access=False)


if __name__ == "__main__":
    print(json.dumps(probe(),indent=2))
