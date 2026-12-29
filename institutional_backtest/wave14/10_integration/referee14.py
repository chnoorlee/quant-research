"""Reconcile registered exclusions without opening any return series."""
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from gate14 import HOME, ALIAS, ENGINE, pinned, policy, require, unique, design


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def verify():
    folders={}
    docs=read(HOME/"peers.json")
    for name,record in docs.items():
        require(Path(name).name==name, "invalid folder")
        f=HOME.parent/name
        require(f.is_dir() and not f.is_symlink(),"unsafe handoff")
        for k,h in record["files"].items():
            require(Path(k).name==k,"unsafe filename")
            pinned(f/k,h)
        folders[name[:2]]=f
    require(len(docs)==4 and sorted(folders)==["01","02","03","06"], "incomplete batch")
    return folders


def audit_a(catalogue, decisions, papers):
    ids=[r[0] for r in catalogue]
    require(ids==sorted(set(ids)) and len(ids)==212, "A census mismatch")
    require(decisions["eligible"]==[] and decisions["stop"] is True, "stop drift")
    require([r[0] for r in papers]==ids[:12], "paper sample order")
    for (name,y,s),(key,result,reasons) in zip(catalogue,decisions["rows"],strict=True):
        require(key==name and reasons and result==("YEAR_VETO" if max(y,s)>2007 else "BLOCKED"),
                "incorrect cutoff or unrecorded exclusion")
    count=Counter(row[1] for row in decisions["rows"])
    doi=[row[2].lower() for row in papers if row[2]]
    return dict(ids=len(ids), publication_late=sum(y>2007 for _,y,_ in catalogue),
                original_sample_late=sum(s>2007 for _,_,s in catalogue),
                cutoff_veto=count["YEAR_VETO"], unresolved=count["BLOCKED"],
                leads=len(papers), distinct_doi_leads=len(set(doi)), missing_doi=len(papers)-len(doi),
                repetitions=len(doi)-len(set(doi)), certified=0)


def identity(folder,rules):
    original=json.loads(pinned(HOME/"initial_engine.json", ALIAS))
    current=json.loads(pinned(folder/"preregistration.json", ENGINE))
    original["candidate_id"]=rules["candidate_id"]
    require(all(current.get(k)==v for k,v in original.items()),"economic rule changed")
    require(current["segments"]==rules["sample"] and current["required_sha256"]==rules["file_sha256"]
            and current["bonferroni"]==69 and current["reserved"]==1, "misaligned implementation")
    item,=read(folder/"candidate_ledger.json")
    require(item["candidate_id"]==rules["candidate_id"] and item["real_returns_read"] is False
            and item["economic_test"] is False and item["raw_p"] is None,"unexpected performance read")


def independent(folder, rules):
    result=read(folder/"evidence.json")
    require(result["return_access"] is False and result["status"]=="BLOCKED"
            and result["design"]["raw_p_strict"]==design()["strict_raw_p"]
            and result["design"]["required_cells"]==design()["minimum_cells"],"audit mismatch")
    for file in ("provenance.json","attribution.json"):
        pointer=read(folder/file)["pointer"]
        require(pointer["oid"]==rules["file_sha256"] and pointer["matches"] is True
                and pointer["bytes"]==132,"pointer drift")
    from statistics import NormalDist
    z=NormalDist().inv_cdf(.975)
    require(result["synthetic_only"]==read(folder/"null_results.json")["simulations"],"null drift")
    bounds=read(HOME/"analytic.json")["brackets"]
    for stat,row in zip(result["synthetic_only"],bounds,strict=True):
        n=stat["draws"]
        p=stat["hits"]/n
        center=(p+z*z/(2*n))/(1+z*z/n)
        half=z*(p*(1-p)/n+z*z/(4*n*n))**.5/(1+z*z/n)
        lo,hi=stat["wilson95"]
        require(n==100000 and (lo,hi)==(round(center-half,7),round(center+half,7)),
                "Wilson interval")
        require(row["n"]==stat["n"] and lo<=row["left"]<=row["right"]<=hi,"null audit")
    return result["license"]


def audit_b(folder, census):
    review=read(folder/"decisions.json")
    metadata=read(folder/"metadata.json")
    rows=review["records"]
    require(review["eligible"]==[] and review["confirmed_mechanisms"]==0 and
            review["status"]=="STOP_BEFORE_RETURNS","B decision drift")
    actual=sorted([i,y,s] for i,y,s,_ in metadata["metadata"])
    require(actual==census and sorted(rows)==[r[0] for r in census],"independent inventory mismatch")
    order=sha256("".join(r[0]+"\n" for r in actual).encode("ascii")).hexdigest()
    require(order==metadata["order_sha256"]==review["order_sha256"],"order mismatch")
    for i,y,end in actual:
        expected="EXCLUDE_YEAR" if max(y,end)>2007 else "BLOCKED"
        require(rows[i]["state"]==expected,"B veto mismatch")
        if expected=="BLOCKED":
            require({"first_public","sample_end","original_orientation"} <= set(rows[i]["gaps"]),
                    "unexplained record")
    a=read(folder.parent/"02_osap_metadata_review_a"/"papers.json")
    corroborated=[]
    for key,_,doi,*rest in a:
        if doi and doi.casefold()==(rows[key].get("doi") or "").casefold():
            corroborated.append(key)
    return dict(ids=len(rows), ordered_ids_sha256=order,
                year_veto=sum(r["state"]=="EXCLUDE_YEAR" for r in rows.values()),
                unresolved=sum(r["state"]=="BLOCKED" for r in rows.values()),
                doi_leads=sum(bool(r.get("doi")) for r in rows.values()),
                shared_doi_leads_only=corroborated,certified=0)


def report():
    rules=policy()
    f=verify()
    identity(f["01"],rules)
    stop=read(HOME/"stop.json")
    dec=json.loads(pinned(f["02"]/"decisions.json",stop["reviewer_a_sha256"]),object_pairs_hook=unique)
    census=read(f["02"]/"catalogue.json")
    a=audit_a(census,dec,read(f["02"]/"papers.json"))
    b=audit_b(f["03"],census)
    cross=read(f["06"]/"cross_check.json")
    require(cross["independent_joint_upper_bound"]==b["certified"]==0
            and cross["matched_bibliography"]==a["ids"]==b["ids"]
            and cross["year_veto"]==a["cutoff_veto"]==b["year_veto"]
            and cross["unresolved_both"]==a["unresolved"]==b["unresolved"]
            and cross["return_access"] is False, "third-party audit mismatch")
    rights=independent(f["06"],rules)
    require(stop["return_access"] is False and stop["joint_upper_bound"]==a["certified"]==0
            and stop["required"]==20,"missing stop")
    item=dict(id=rules["candidate_id"], status=stop["state"],market="US",scope="aggregate_history",
              raw_p=None,adjusted_p=None,performance=None,economic_test=False,real_returns_read=False)
    return dict(prior=60,new=1,total=61,prior_denominator=68,reserved=1,denominator=69,
                candidates=[item],review_a=a,review_b=b,license=rights,certified_intersection=0,
                pool_frozen=False,return_access=False,alpha_found=False,verified_prospective_days=0,
                historical_survivors=0,capital=0,status="research_only")


if __name__=="__main__":
    print(json.dumps(report(),indent=2,allow_nan=False))
