"""Cross-hypothesis dependence screen for approved, pseudonymous research metadata.

No CLI or data access. Never use confidential inputs here. Similarity cannot prove
independence. A clean screen still requires calendar- and issuer-clustered review.
"""
from datetime import date


def exposure(rows):
    seen = set()
    issuers, plans, windows = set(), set(), []
    for row in rows:
        if set(row) != {"issuer", "plan", "first", "last", "leg"}:
            raise ValueError("invalid exposure schema")
        if not all(type(v) is str and v and v == v.strip() for v in row.values()):
            raise ValueError("invalid exposure")
        issuer, plan = row["issuer"], row["plan"]
        if row["leg"] not in ("event", "control"):
            raise ValueError("unknown leg")
        a, b = date.fromisoformat(row["first"]), date.fromisoformat(row["last"])
        key = (issuer, plan, a, b, row["leg"])
        if a > b or key in seen:
            raise ValueError("reversed or duplicate window")
        seen.add(key)
        issuers.add(issuer)
        if row["leg"] == "event":
            plans.add((issuer, plan))
        windows.append((a, b, issuer))
    return issuers, plans, windows


def overlap(left, right):
    i, p, a = exposure(left)
    j, q, b = exposure(right)
    if not a or not b:
        return {"status": "unknown", "independent": False}
    common = same = 0
    # Inclusive closed windows, including control legs and delayed liquidation.
    for start, end, issuer in a:
        for other_start, other_end, other_issuer in b:
            if other_start <= end and start <= other_end:
                common += 1
                same += issuer == other_issuer
    return dict(status="cluster_review" if i & j or common else "no_direct_overlap_detected",
                independent=False, shared_issuers=len(i & j), shared_plans=len(p & q),
                concurrent_pairs=common, overlapping_issuer_pairs=same)
