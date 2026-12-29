"""One additional correction-title page per issuer. No inference from absence."""

from cn08_panel import API, LOG, CODES, ThreadPoolExecutor, json, fetch, Path, re


def probe(c):
    params = dict(source[c + "_1"]["params"], searchkey="更正")
    try:
        obj = json.loads(fetch(c, API, params))
        a = obj["announcements"] or []
        if any(r["secCode"] != c for r in a):
            return {"error": "ISSUER"}
        return dict(
            total=obj["totalAnnouncement"],
            complete=len(a) == obj["totalAnnouncement"],
            annual_flags=[
                r["announcementId"]
                for r in a
                if re.search(
                    "年报|年度报告", re.sub("<[^>]+>", "", r["announcementTitle"])
                )
            ],
        )
    except (OSError, KeyError, ValueError, TypeError) as e:
        return {"error": type(e).__name__}


if __name__ == "__main__":
    source = json.loads(Path("observations.json").read_text())["inputs"]
    with ThreadPoolExecutor(3) as pool:
        rows = dict(zip(CODES, pool.map(probe, CODES)))
    print(json.dumps(dict(inputs=LOG, checks=rows), indent=2, sort_keys=True))
