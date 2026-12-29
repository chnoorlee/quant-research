"""Public Employment Situation timing diagnostic. No activations or backfills."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path
import re
import stat
import sys
from zoneinfo import ZoneInfo

HOME = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
UTC = timezone.utc
LOCK = "4af772da76807e9e412003467b0fbcca1ed25b7ea303ba58b36495635e953ced"
DATES = "790895e3f303ccca79058bfc9e8884d3a0ba95ee9d68604744ad46ff8fc3e667"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(path, expected):
    check(path.is_file() and not path.is_symlink(), "invalid file")
    data = path.read_bytes()
    check(sha256(data).hexdigest() == expected, "file drift")
    return json.loads(data)


def utcnow():
    return datetime.now(UTC)


def calendar():
    rules = pin(HOME/"preregistration.json", LOCK)
    schedule = pin(HOME/"schedule.json", DATES)
    check(rules["schedule"] == schedule["source"], "wrong calendar")
    last = datetime.fromisoformat(schedule["retrieved_utc"])
    rows = []
    for date in schedule["dates"]:
        t = datetime.fromisoformat(date+"T08:30").replace(tzinfo=ET)
        check(t > last and t.weekday() < 5, "nonfuture slot")
        last = t
        rows.append(dict(reference=(t.replace(day=1)-timedelta(days=1)).strftime("%Y-%m"),
                         local=t.isoformat(), embargo=t.astimezone(UTC).isoformat(),
                         start=(t+timedelta(seconds=60)).astimezone(UTC).isoformat(),
                         end=(t+timedelta(seconds=600)).astimezone(UTC).isoformat(),
                         calendar_sha256=schedule["sha256"]))
    return rows


def window(slot, now):
    check(now.tzinfo is not None, "naive clock")
    return datetime.fromisoformat(slot["start"]) <= now <= datetime.fromisoformat(slot["end"])


class Bulletin(HTMLParser):
    """Read exactly one visible preformatted release, never script or comment text."""
    def __init__(self):
        super().__init__()
        self.skip = []
        self.blocks = []
        self.visible = []
        self.active = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template", "noscript"):
            self.skip.append(tag)
        elif tag == "pre" and not self.skip:
            check(not self.active and not dict(attrs).keys() & {"hidden", "style"}, "hidden block")
            self.blocks.append([])
            self.active = True

    def handle_endtag(self, tag):
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()
        elif tag == "pre" and not self.skip:
            self.active = False

    def handle_data(self, data):
        if not self.skip:
            self.visible.append(data)
        if self.active and not self.skip:
            self.blocks[-1].append(data)

    def release(self):
        self.close()
        check(not self.active and not self.skip and len(self.blocks) == 1, "ambiguous bulletin")
        return " ".join(" ".join(self.blocks[0]).upper().split())


def validate(slot, body, headers, sent, received):
    check(window(slot, sent) and window(slot, received) and sent <= received, "outside window")
    check(headers.get("age", "0") == "0" and
          headers["content-type"].split(";")[0].lower() == "text/html", "cache or type")
    server = parsedate_to_datetime(headers["date"])
    check(server.tzinfo is not None and sent-timedelta(seconds=2) <= server <= received+timedelta(seconds=2),
          "server clock mismatch")
    t = datetime.fromisoformat(slot["embargo"]).astimezone(ET)
    if "last-modified" in headers:
        check(t <= parsedate_to_datetime(headers["last-modified"]) <= received, "stale version")
    raw = body.decode("utf-8")
    parser = Bulletin()
    parser.feed(raw)
    text = parser.release()
    month = datetime.strptime(slot["reference"], "%Y-%m").strftime("%B %Y").upper()
    check(re.findall(r"THE EMPLOYMENT SITUATION\s*[-–—]+\s*([A-Z]+ \d{4})\b", text) == [month],
          "ambiguous reference month")
    stamp = t.strftime("%A, %B ")+str(t.day)+t.strftime(", %Y")
    check(re.search(r"\b8:30 A\.M\. \(ET\) "+re.escape(stamp.upper())+r"\b", text), "wrong embargo")
    ids = set(re.findall(r"\bUSDL-\d{2}-\d{4}\b", text))
    check(ids == set(re.findall(r"\bUSDL-\d{2}-\d{4}\b", " ".join(parser.visible).upper())),
          "conflicting page identifier")
    check(len(ids) == 1 and next(iter(ids)).startswith(t.strftime("USDL-%y-")), "ambiguous release ID")
    return dict(release_id=ids.pop(), body_sha256=sha256(body).hexdigest(),
                response_date=server.isoformat(), elapsed_seconds=(received-t).total_seconds())


def fetch():
    # Fixed government host, TLS verification, no redirection or account configuration.
    c = http.client.HTTPSConnection("www.bls.gov", timeout=12)
    try:
        c.request("GET", "/news.release/empsit.nr0.htm",
                  headers={"User-Agent": "PublicResearchTiming/1.0", "Cache-Control":"no-cache"})
        response = c.getresponse()
        check(response.status == 200, "unexpected HTTP status "+str(response.status))
        headers = {}
        for k, v in response.getheaders():
            k = k.lower()
            if k in ("date", "content-type", "last-modified", "age"):
                check(k not in headers, "ambiguous HTTP metadata")
                headers[k] = v
        body = response.read(2_000_001)
        check(0 < len(body) <= 2_000_000, "response size")
        return body, headers
    finally:
        c.close()


def observe(root, now=utcnow, read=fetch):
    start = now()
    slots = [s for s in calendar() if window(s, start)]
    check(len(slots) == 1, "no active slot")
    slot, = slots
    check(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(), "invalid local root")
    st = root.stat()
    check(st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700, "owner or mode")
    check(not any((p/".git").exists() or (p/".git").is_symlink() for p in (root, *root.parents)),
          "use a non-Git directory")
    # One persistent root for the entire study. A partial file consumes the slot.
    with (root/(slot["reference"]+".jsonl")).open("x", encoding="utf-8") as out:
        def log(record):
            out.write(json.dumps(record, sort_keys=True)+"\n")
            out.flush()
            os.fsync(out.fileno())
        sent = now()
        check(window(slot, sent), "expired before request")
        log(dict(slot=slot, requested=sent.isoformat(), policy=LOCK))
        try:
            body, headers = read()
            received = now()
            summary = validate(slot, body, headers, sent, received)
        except Exception as exc:
            log(dict(status="BLOCKED", error=type(exc).__name__, verified_days=0))
            raise
        record = dict(status="LOCAL_ONLY", received=received.isoformat(), **summary,
                      external_witness=False, first_publication_verified=False, verified_days=0)
        log(record)
        return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--observe", type=Path, help="existing private study directory")
    parser.add_argument("--policy-and-calendar-rechecked", action="store_true")
    args = parser.parse_args()
    if args.observe:
        if not args.policy_and_calendar_rechecked:
            parser.error("recheck official permissions and calendar first")
        print(json.dumps(observe(args.observe)))
    else:
        print(json.dumps(calendar(), indent=2))
