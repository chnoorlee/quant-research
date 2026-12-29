"""Independent post-freeze reconciliation using only public summary statistics."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from director13 import baseline, family, aggregate, close
from observe13 import HOME, pin, check
from agenda13 import agenda, peer


def read(folder, name):
    return json.loads((folder/name).read_bytes())


def verify():
    src = read(HOME, "peers.json")
    folders = {}
    for name, entry in src.items():
        f = peer(name, False)
        check(not f.is_symlink() and f.is_dir(), "bad peer folder")
        state = entry["files"] | entry["integration_fixes"]
        for rel, key in state.items():
            check(Path(rel).name == rel, "path escape")
            pin_bytes(f/rel, key)
        m = read(f, "manifest.json")["sha256"]
        for rel, key in m.items():
            path = (f/rel).resolve()
            check(path.is_relative_to(HOME.parents[1]), "outside research tree")
            pin_bytes(path, key)
        check({n for n in m if "/" not in n} == set(state)-{"manifest.json", "WORKER_DONE.md"},
              "incomplete inventory")
        folders[name[:2]] = f
    check(sorted(folders) == ["01","04","05","06","07"], "incomplete handoff")
    return folders


def pin_bytes(path, expected):
    from hashlib import sha256
    check(path.is_file() and not path.is_symlink()
          and sha256(path.read_bytes()).hexdigest() == expected, "drift "+path.name)


def report():
    prior = baseline()
    folders = verify()
    ledgers = {role:read(folder, "candidate_ledger.json") for role,folder in folders.items()}
    ids = {x["id"] for rows in prior["markets"].values() for x in rows}
    for role, key in [("04","existing_id"), ("05","replication_of")]:
        check(ledgers[role][key] in ids, "unlinked diagnostic")
    for role in ("04","05","06"):
        check(ledgers[role]["candidates"] == [] and ledgers[role]["alpha_found"] is False,
              "unexpected trial")
    us, = ledgers["01"]
    cn, = ledgers["07"]["candidates"]
    check(us["candidate_id"] == "w13_us_style_risk_balance_v1" and us["status"]=="rejected"
          and us["historical_survivor"] is False and us["economic_test"] is True
          and us["alpha_found"] is False and us["verified_days"] == 0, "US drift")
    check(cn["id"] == "CN13_PUBLIC_GATE" and cn["status"]=="data_blocked"
          and cn["economic_test"] is False and cn["raw_p"] is None and cn["verified_days"] == 0
          and ledgers["07"]["alpha_found"] is False, "CN drift")
    detail = aggregate(read(folders["01"], "results.json"), read(folders["01"], "budget.json"))
    close(us["raw_p"], detail["p"])
    check(read(HOME,"agenda.json")["windows"] == agenda(), "agenda drift")
    return dict(prior=58, new=2, total=60, economic_tests=1, single_stock_tests=0,
                budget=family([detail["p"],None],9),
                markets={"US":[dict(id=us["candidate_id"], **detail)],
                         "CN":[dict(id=cn["id"], scope="feasibility", decision=cn["status"],
                                    economic_test=False, raw_p=None)]},
                existing_only=[ledgers["04"]["existing_id"],ledgers["05"]["replication_of"]],
                historical_survivors=0, verified_prospective_days=0, independent_witnesses=0,
                alpha_found=False, capital=0, status="research_only")


if __name__ == "__main__":
    print(json.dumps(report(),indent=2,allow_nan=False))
