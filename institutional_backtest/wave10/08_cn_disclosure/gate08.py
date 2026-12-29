"""Offline review of provenance. Calendar diagnostics never authorize trading."""

from datetime import date, datetime, timedelta, time
from email.utils import parsedate_to_datetime
from cn08_panel import Path, json, SH, CODES, STATIC

ROOT = Path(__file__).resolve().parent


def sessions(day, checks):
    y = day.year
    if y not in (2024, 2025) or day.month != 4 or checks.get(f"sh{y}") is not True:
        raise ValueError("calendar scope")
    valid = []
    for m, n in [(4, 30), (5, 31)]:
        mask = checks.get(f"sz{y}-{m:02}")
        if not isinstance(mask, str) or len(mask) != n:
            raise ValueError("month length")
        for i, bit in enumerate(mask, 1):
            d = date(y, m, i)
            open_day = d.weekday() < 5 and not (
                m == 4 and 4 <= i <= 6 or m == 5 and i <= 5
            )
            if bit != str(int(open_day)):
                raise ValueError("calendar disagreement")
            if d > day and open_day:
                valid.append(d)
    if len(valid) < 7:
        raise ValueError("short horizon")
    return valid[:7]


def release_errors(row, receipt=None):
    """Receipt argument must come from an independently authenticated archive."""
    reasons = []
    stamp = datetime.fromisoformat(row["stamp"])
    if stamp.utcoffset() != timedelta(hours=8):
        reasons.append("ZONE")
    if stamp.time() == time.min:
        reasons.append("DATE_ONLY")
    if (
        not receipt
        or not row.get("sha256")
        or any(row.get(k) != receipt.get(k) for k in ("key", "sha256", "id", "stamp"))
    ):
        reasons.append("NO_BOUND_RECEIPT")
    if not receipt or receipt.get("chain_complete") is not True:
        reasons.append("CHAIN_UNPROVEN")
    return reasons


def review(data, checks, prior, corrections):
    records = data["events"]
    if sorted(x["key"] for x in records) != sorted(
        f"{c}_{y}" for c in CODES for y in [2023, 2024]
    ):
        raise ValueError("panel drift")
    results = []
    for row in records:
        key = row["key"]
        reasons = list(row["issues"])
        extra = corrections.get(key[:6], {})
        if extra.get("complete") is not True or extra.get("annual_flags") != []:
            reasons.append("CORRECTION_REVIEW")
        out = dict(key=key, reasons=reasons)
        src = data["inputs"].get(key, {})
        if (
            not row.get("identity")
            or not row.get("sha256")
            or row["sha256"] != src.get("sha256")
        ):
            reasons.append("PDF_UNBOUND")
        if key in prior:
            out["prior_matches"] = row.get("sha256") == prior[key]["sha256"]
            if not out["prior_matches"]:
                reasons.append("BYTE_DRIFT")
        if row.get("stamp"):
            reasons.extend(release_errors(row))
            d = date.fromisoformat(row["stamp"][:10])
            if src.get("url") != f"{STATIC}finalpage/{d}/{row['id']}.PDF":
                reasons.append("LINK")
            if src.get("modified"):
                out["modified_day_offset"] = (
                    parsedate_to_datetime(src["modified"]).astimezone(SH).date() - d
                ).days
            try:
                days = sessions(d, checks)
                out["calendar_only"] = [str(days[i]) for i in [0, 1, 6]]
                out["delay_days"] = (days[0] - d).days
            except ValueError:
                reasons.append("CALENDAR")
        else:
            reasons.append("NO_METADATA")
        reasons.extend(["NO_PIT_UNIVERSE", "NO_AUDITED_EXECUTION"])
        results.append(out)
    return dict(
        rows=results, eligible=sum(not x["reasons"] for x in results), performance=None
    )


if __name__ == "__main__":

    def read(path):
        return json.loads((ROOT / path).read_text())

    print(
        json.dumps(
            review(
                read("observations.json"),
                read("calendar.json")["checks"],
                read("../../next_wave/08_cn_disclosure/evidence.json")["sources"],
                read("corrections.json")["checks"],
            ),
            indent=2,
        )
    )
