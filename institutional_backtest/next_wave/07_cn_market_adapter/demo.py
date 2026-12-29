"""Run from this directory. Network access only with --probe."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

from cn07 import replay, amount

URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh600519,day,2024-01-02,2024-01-04,3,"
CAL = "https://www.sse.com.cn/disclosure/announcement/general/c/c_20231226_5733939.shtml"
DAYS = ["2024-01-02", "2024-01-03", "2024-01-04"]


def read(url, sources):
    with urlopen(url, timeout=15) as r:
        data = r.read(100001)
    if len(data) > 100000:
        raise ValueError("response exceeds diagnostic bound")
    sources.append(dict(url=url, retrieved_utc=datetime.now(timezone.utc).isoformat(),
                        sha256=sha256(data).hexdigest(), bytes=len(data)))
    return data


def rows(blob, key):
    data = json.loads(blob)
    if data["code"] != 0:
        raise ValueError("provider status")
    values = data["data"]["sh600519"][key]
    if [v[0] for v in values] != DAYS:
        raise ValueError("calendar mismatch")
    for v in values:
        op, close, high, low, volume = map(amount, v[1:6])
        if not (volume and 0 < low <= min(op, close) <= max(op, close) <= high):
            raise ValueError("invalid quote")
    return values


def probe():
    sources = []
    calendar = read(CAL, sources).decode()
    if "1月2日" not in calendar or "照常开市" not in calendar:
        raise ValueError("calendar requires re-audit")
    raw = rows(read(URL, sources), "day")
    adj = rows(read(URL+"qfq", sources), "qfqday")
    bars = [dict(date=v[0], raw_open=v[1], listed=None, halted=None,
                 action_clear=None, band="unknown") for v in raw]
    fees = json.loads(Path("fixture.json").read_text())["fees"]
    runs = {}
    for bp in (0, 10, 25, 50):
        r = replay("600519.XSHG", DAYS, bars, [[DAYS[0], 100], [DAYS[1], -100]],
                   fees, slip_bp=bp)
        runs[bp] = [e["status"] for e in r["events"]]
    return dict(sources=sources, symbol="600519.XSHG", sessions=len(raw),
                differing_opens=sum(amount(v[1]) != amount(w[1]) for v,w in zip(raw, adj)),
                research_only=True, pit=False, outcomes_by_slippage_bp=runs)


if __name__ == "__main__":
    if sys.argv[1:] == ["--probe"]:
        output = probe()
    elif len(sys.argv) == 2:
        output = replay(**json.loads(Path(sys.argv[1]).read_text()))
    else:
        raise SystemExit("python3 demo.py <input.json> | --probe")
    print(json.dumps(output, indent=2))
