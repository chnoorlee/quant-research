"""Read-only metadata referee. No panel input, no release function."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import NormalDist

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[1]
FREEZE = "280e2b4ac0a402f5eee2ba483742541c2d0ba1a3ec16a19968379bc54d80d17e"
ENGINE = "b47152df4bd161c4c5e597e558993f2e33e8088db2f99ddbc62952323915cdf7"
ALIAS = "5d974bd2b1d855a950c291a210621cc6c13b4456886c80443c765fcd5512fa27"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate key")
    return dict(pairs)


def pinned(path, expected):
    require(not path.is_symlink() and path.is_file(), "missing evidence")
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == expected, "drift: "+path.name)
    return raw


def policy():
    rules = json.loads(pinned(HOME/"preregistration.json", FREEZE), object_pairs_hook=unique)
    for rel,h in rules["pins"].items():
        # Byte identity only. No historical performance is used in the decision.
        pinned(ROOT/rel,h)
    return rules


def budget(attempts=1):
    require(type(attempts) is int and attempts >= 1, "cannot refund registration")
    p = policy()
    batch = max(p["reserved"], attempts)
    d = p["prior_floor"]+batch
    return dict(registered=p["prior"]+attempts, batch=batch, denominator=d,
                halt=attempts>p["reserved"], strict_raw_p=f"1/{20*d}",
                z=NormalDist().inv_cdf(1-.05/d))


def design():
    b = budget()
    windows = []
    for lo, hi, n in policy()["sample"]:
        months = 12*(hi-lo+1)
        require(months-4 == n, "calendar mismatch")
        windows.append(dict(start=str(lo)+"-05", end=str(hi)+"-12", months=n,
                            lag6_pairs=n-6, first_inputs=[str(lo)+"-0"+str(m) for m in (1,2,3)],
                            skipped=str(lo)+"-04"))
    return dict(**b, windows=windows, required_months=204, minimum_cells=20*204,
                minimum_selected=4, rolling_carry=False, true_forward_days=0)


def month(key):
    require(isinstance(key,str) and re.fullmatch(r"[12][0-9]{3}-[01][0-9]",key), "month")
    dt = datetime.strptime(key, "%Y-%m")
    return dt.year*12+dt.month-1


def qualify(item):
    # Canonical projection of a fully reviewed file, not an author self-attestation.
    if not all(item.get(k) is True for k in ("original", "orientation_verified",
                                              "novel", "prior_clear", "primary_sources")):
        return False
    last = max(month(item[k]) for k in ("sample_end","first_public","publication"))
    if last > month("2007-12") or month("2009-01")-last-1 < 12:
        return False
    doi, mechanism = item["doi"], item["mechanism"]
    return bool(re.fullmatch(r"10\.[0-9]{4,9}/[a-z0-9._;()/:+-]+",doi)
                and re.fullmatch(r"[a-z][a-z0-9_-]*",mechanism)
                and type(item["sign"]) is int and item["sign"] in (-1,1))


def components(rows):
    """Union by DOI OR economic mechanism. Keep the ASCII-minimum label per component."""
    groups = []
    for name, item in sorted(rows.items()):
        tags = {("doi",item["doi"]),("mechanism",item["mechanism"])}
        members = {name}
        keep = []
        for prior, labels in groups:
            if prior & tags:
                members |= labels
                tags |= prior
            else:
                keep.append((prior,labels))
        groups = keep+[(tags,members)]
    return sorted(sorted(g) for _,g in groups)


def reconcile(left, right, census):
    require(len(set(census))==len(census)>0 and all(type(k) is str and k.isascii()
            and k.isprintable() and k.strip()==k and k for k in census), "bad census")
    require(len({name.casefold() for name in census}) == len(census), "case collision")
    require(set(left)==set(right)==set(census), "inventory mismatch")
    eligible = {}
    rejected = {}
    for name in sorted(census):
        a,b = left[name],right[name]
        if a.get("eligible") is not True or b.get("eligible") is not True:
            rejected[name] = "not jointly approved"
        elif a != b:
            rejected[name] = "disagreement"
        elif not (qualify(a) and qualify(b)):
            rejected[name] = "date, definition or provenance veto"
        else:
            eligible[name] = a
    groups = components(eligible)
    for group in groups:
        for name in group[1:]:
            rejected[name] = "duplicate of "+group[0]
    return dict(provisional=[g[0] for g in groups], exclusions=rejected,
                minimum_met=len(groups)>=20, return_access=False)


def upper_bound(a, b):
    """An independently established small upper bound is sufficient to veto, never admit."""
    require(all(type(n) is int and n >= 0 for n in (a,b)), "invalid counts")
    return dict(max_joint=min(a,b), insufficient=min(a,b)<20, return_access=False)


if __name__ == "__main__":
    print(json.dumps(design(),indent=2))
