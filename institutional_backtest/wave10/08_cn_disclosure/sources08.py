import json, re
from cn08_panel import fetch, LOG, ThreadPoolExecutor

URLS = {
    f"sz{year}-{m}": f"https://www.szse.cn/api/report/exchange/onepersistenthour/monthList?month={year}-{m}"
    for year in (2024, 2025)
    for m in ("04", "05")
}
URLS.update(
    sh2024="https://www.sse.com.cn/disclosure/announcement/general/c/c_20231226_5733939.shtml",
    sh2025="https://www.sse.com.cn/disclosure/announcement/general/c/c_20241223_10767108.shtml",
    detail="https://www.cninfo.com.cn/new/announcement/bulletin_detail?announceId=1219506504&flag=true",
)


def read(k):
    try:
        b = fetch(k, URLS[k])
        if k.startswith("sz"):
            data = json.loads(b)["data"]
            return (
                "".join(x["jybz"] for x in data)
                if all(
                    x["jyrq"] == f"{k[2:]}-{i:02}" and x["jybz"] in ("0", "1")
                    for i, x in enumerate(data, 1)
                )
                else None
            )
        if k.startswith("sh"):
            s = re.sub(r"<[^>]+>|\s", "", b.decode())
            return all(
                re.search(word + r".{0,45}" + end, s)
                for word, end in [
                    ("清明节：4月4日", "4月8日" if k == "sh2024" else "4月7日"),
                    ("劳动节：5月1日", "5月6日"),
                ]
            )
        return "response_only"
    except (OSError, ValueError, KeyError, TypeError) as e:
        LOG[k]["failure"] = type(e).__name__
        return None


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        out = dict(zip(URLS, pool.map(read, URLS)))
    print(json.dumps(dict(inputs=LOG, checks=out), sort_keys=True, indent=2))
