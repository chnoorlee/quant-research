"""Independent Wave 10 controls. Read only reviewed inputs. No network access."""
from collections import defaultdict
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from director import HERE, ROOT, baseline, verify, adjust

BASE = "70118e2bcc120ca8e57282983d8b7072d43774f4"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_bytes())


def inventory():
    pins = read(HERE / "handoff_pins.json")
    peers = read(HERE / "peers.json")
    require(len(pins) == 9 and pins.keys() == peers.keys(), "missing peer")
    for role, peer in peers.items():
        path = HERE.parent / role
        require(not path.is_symlink(), role)
        for name, digest in peer["files"].items():
            require(Path(name).name == name, name)
            verify(path / name, digest)
        verify(path / "preregistration.json", pins[role]["sha256"])
        manifest = read(path / "manifest.json")
        require(BASE in manifest.values(), "base")
        require(peer["implementation"] in (path / "WORKER_DONE.md").read_text(), "receipt")
        for name, digest in manifest["sha256"].items():
            target = path / name
            require(target.resolve().is_relative_to(ROOT), "outside repository")
            verify(target, digest)
    return [HERE.parent / role for role in sorted(peers)]


def crosscheck(folder):
    """Compute date-weighted contrasts from event slots without importing the study."""
    import exchange_calendars as xc
    import pandas as pd
    from statistics import mean
    days = xc.get_calendar("XNYS", start="2022-12-01", end="2026-07-15").sessions
    op = pd.read_parquet(ROOT / "data_cache/open.parquet")
    vol = pd.read_parquet(ROOT / "data_cache/volume.parquet")
    require(op.loc[days[0]:days[-1]].index.equals(days), "independent session mismatch")
    rows = read(folder / "extended.json")
    groups = read(folder / "preregistration.json")["groups"]
    original = read(folder / "round_c.json")
    values = defaultdict(list)
    for names in groups.values():
        for name in names:
            last = -10
            for i in sorted(rows[name]["events"]):
                if i < last + 5:
                    continue
                last = i
                if not "2026-01-01" <= days[i].date().isoformat() <= "2026-06-30":
                    continue
                peers = [n for n in names if n != name and
                         set(range(i-5, i+1)).isdisjoint(rows[n]["any8"])]
                if not peers:
                    continue
                a, b = days[i+1], days[i+6]
                for k in peers + [name]:
                    require(all(math.isfinite(x) and x > 0 for frame in (op, vol)
                                for x in (frame.at[a, k], frame.at[b, k])), "endpoint")
                values[i].append(op.at[b, name] / op.at[a, name] -
                                 mean(op.at[b, n] / op.at[a, n] for n in peers))
    daily = {i: mean(v) for i, v in values.items()}
    require(len(daily) == 24 and sum(map(len, values.values())) == 28, "matched sample")
    for bp, reported in original["net_bp"].items():
        require(abs(mean(daily.values())*10000-2*int(bp)-reported) < 1e-8, "cost contrast")
    mu = mean(daily.values())
    variance = sum((x-mu)*(y-mu)*max(0, 1-abs(i-j)/11)
                   for i, x in daily.items() for j, y in daily.items())
    se = math.sqrt(variance)/len(daily)
    p = math.erfc((mu-.002)/se/math.sqrt(2))/2
    require(abs(p-original["hac"]["p"]) < 1e-10, "HAC")
    return dict(events=28, dates=len(daily), primary_bp=(mu-.002)*10000, p=p,
                bh_and_bonferroni=list(adjust([p], 50)[0]), sensitivity_51=list(adjust([p], 51)[0]))


def ledger():
    old = baseline()
    folders = inventory()
    entries = []
    for i, folder in enumerate(folders, 1):
        d = read(folder / "candidate_ledger.json")
        require(d["alpha_found"] is False and len(d["candidates"]) == int(i == 4), "trial drift")
        kind = "new" if i == 4 else "diagnostic" if i in (6, 7) else "replication"
        entries.append(dict(role=folder.name, kind=kind, record=d))
    require(entries[3]["record"]["candidates"][0]["id"] == "w10_04_cnms_close_lag1", "ID")
    a, b, c, f, e, q, h, j, k = folders
    cohorts = read(a/"audit.json")["cohorts"]
    before = read(a/"round_b.json")["cohorts"]
    require([x["after_quarantine"]-y["after_quarantine"] for x,y in zip(before,cohorts)]
            == [27,16,27] and not any(x["return_gate"] for x in cohorts), "01")
    panel = read(b/"results.json")
    require(panel["panel"]["candidate"]["issuers"] == 15 and panel["performance"] is None, "02")
    require(read(c/"round_b.json")["status"] == "blocked" and
            read(c/"round_c.json")["status"] == "rejected", "03")
    receipts = read(f/"evidence.json")["audit"]
    monthly = [r for r in receipts["days"] if r["role"] == "monthly"]
    require(len(monthly) == 4 and all(r["local_only"] == "no_receipt" for r in monthly)
            and receipts["performance"] is None, "04")
    oil = read(e/"audit.json")
    require(oil["parsed"] == 53 and oil["authenticated_first_prints"] == 0
            and oil["table_sample"]["effective"] < 40 and not oil["performance_allowed"], "05")
    panels = read(q/"evidence.json")
    require(len(panels["panels"]) == 7 and panels["admitted_panels"] == 0
            and not panels["errors"] and panels["verified_prospective_days"] == 0, "06")
    cn = read(h/"evidence.json")
    require(cn["status_days"] == 6 and cn["complete_days"] == 0 and cn["returns"] is None, "07")
    docs = read(j/"audit.json")
    require(len(docs["rows"]) == 12 and docs["eligible"] == 0 and docs["performance"] is None
            and all("DATE_ONLY" in x["reasons"] for x in docs["rows"]), "08")
    windows = read(k/"rejected.json")
    require(len(windows["rejected"]) == 3 and windows["returns"] is None and
            all(x["sohu_matches"] == 3 and x["missing"] for x in windows["rejected"]), "09")
    return dict(prior=old["global_registered_trials"], new=1, total=50, historical_survivors=0,
                verified_prospective_days=0, alpha_found=False, capital=0, status="research_only",
                entries=entries, disclosure_recheck=crosscheck(c))


def replay():
    folders = inventory()
    for i, cmd, name, code in [(4,"replay10.py",None,0),(6,"audit06.py","evidence.json",0),
                              (6,"audit06.py --require-admission","evidence.json",2),
                              (7,"gate10.py","evidence.json",0),(8,"gate08.py","audit.json",0),
                              (9,"bounds09.py","rejected.json",0)]:
        folder = folders[i-1]
        proc = subprocess.run([sys.executable,"-B",*cmd.split()],cwd=folder,stdout=subprocess.PIPE)
        require(proc.returncode == code and (not name or proc.stdout == (folder/name).read_bytes()), cmd)
    with tempfile.TemporaryDirectory() as tmp:
        for source, name in [("metadata", "round_b"), ("extended", "round_c")]:
            dest = Path(tmp)/name
            subprocess.run([sys.executable,"-B","replicate.py",source+".json",str(dest)],
                           cwd=folders[2], stdout=subprocess.DEVNULL, check=True)
            require(dest.read_bytes() == (folders[2]/(name+".json")).read_bytes(), name)


if __name__ == "__main__":
    output = ledger()
    if "--verify" in sys.argv:
        replay()
        require(output == read(HERE/"global_ledger.json"), "ledger drift")
        print("Verified baseline, nine handoffs, independent contrasts and offline CLI outputs")
    else:
        print(json.dumps(output, indent=2, allow_nan=False))
