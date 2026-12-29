"""Upper bounds on sample support, not investment capacity or realized sample sizes."""
from datetime import date, timedelta
from pathlib import Path
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parent))
from intake import intake
from budget import feasibility


def max_blocks(first, last, span, *, weekdays=False):
    """Pack disjoint blocks. Ignoring holidays can only inflate this bound."""
    start, end = map(date.fromisoformat, (first, last))
    if end < start or type(span) is not int or span <= 0:
        raise ValueError("bad interval")
    n = (end - start).days + 1
    allowed = sum(not weekdays or (start + timedelta(days=i)).weekday() < 5 for i in range(n))
    return {"start": first, "end": last, "potential_days": allowed, "block": span,
            "upper_bound": allowed // span}


def design_limits():
    """Hand-coded dimensions reviewed against frozen sources.json, no market outcomes."""
    batch = intake()
    quarters = [max_blocks(a, b, 20) for a, b in
                [("2026-04-01", "2026-06-30"), ("2026-07-01", "2026-09-30")]]
    window = ("2026-07-01", "2026-12-15", 10)
    components = max_blocks(*window)
    limits = {"01": (2, 20, "annual cohorts"),
              "02": (max(q["upper_bound"] for q in quarters), 24, "20-session blocks per quarter"),
              "03": (components["upper_bound"], 20, "disjoint 10-session label intervals")}
    tests = []
    for role, (upper, minimum, units) in limits.items():
        for row in batch["packets"][role]["attempts"]:
            tests.append(dict(id=row["id"], unit=units, maximum=upper, minimum=minimum,
                              impossible_in_pilot=upper < minimum))
    return dict(scope="planning only, no return observations", as_of=batch["as_of"],
                quarters=quarters, calendar_ceiling=components,
                weekday_ceiling=max_blocks(*window, weekdays=True), tests=tests,
                planning_only=feasibility())


if __name__ == "__main__":
    print(json.dumps(design_limits(), indent=2))
