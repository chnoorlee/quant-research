"""Wave 15 sealed reconciliation. Does not provide an admission pathway."""
import sys
from pathlib import Path
from calendar import monthrange
from datetime import date
import json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from recount15 import HERE, check, read, checked, reconcile

PRIORITY='AM AOP Activism1 AdExp AgeIPO AnnouncementReturn'.split()


def latest(marker):
    if marker is None:
        return None
    if len(marker)==7:
        year,month=map(int, marker.split('-'))
        marker=date(year,month,monthrange(year,month)[1]).isoformat()
    return date.fromisoformat(marker).isoformat()


def compare(a,b,ids):
    check(len(ids)==len(set(ids))==139 and ids[:6]==PRIORITY and ids[6:]==sorted(ids[6:]))
    check(set(a)==set(b)==set(PRIORITY))
    joint={}
    for key in PRIORITY:
        l,r=a[key],b[key]
        check(l['doi'].lower()==r['doi'].lower() and l['issue']==r['issue'])
        check(l['paper_end']==r['sample_end'])
        marker=r['public_marker']
        if marker:
            check(marker in (l['online'],l['issue']))
        joint[key]=dict(doi=l['doi'],issue=l['issue'],paper_month=l['paper_end'],
                        public_no_later_than_conditional=latest(marker),
                        earliest_public=None,strict=False,
                        chronology_conflict=key=='AOP',qualified_for_pool=False)
    return dict(queue=len(ids), remaining=ids[6:], joint=joint,
                matching_months=sum(r['paper_month'] is not None for r in joint.values()),
                upper_only=sum(r['public_no_later_than_conditional'] is not None for r in joint.values()),
                strict_joint=0)


def result(folder):
    roles={}
    for name,item in read(HERE/'peer_locks.json').items():
        path=folder/name
        checked(path/Path(item['filename']).name,item['sha256'])
        roles[name[:2]]=path
    ids=read(roles['03']/'order.json')['ids']
    old=next((HERE.parents[1]/'wave14').glob('03_*/decisions.json'))
    check(set(ids)=={i for i,r in read(old)['records'].items() if r['state']=='BLOCKED'})
    literature=compare(read(roles['02']/'evidence.json'),read(roles['03']/'priority.json'),ids)
    a=read(roles["02"]/"decisions.json")
    b=read(roles["03"]/"evidence.json")
    check(a["strict_eligible"]==a["future_admissions"]==[] and a["new_trials"]==0)
    check(b["qualified"]==b["trials_added"]==0)
    check([r[0] for r in a["queue"]]==ids==[r["id"] for r in b["rows"]])
    for r in b["rows"]:
        check(r["exact_first_public"] is None)
        k=r["id"]
        if k not in PRIORITY:
            continue
        row=literature["joint"][k]
        l=a["priority"][k]
        check(l["first_public_exact"] is None and l["strict_wave14"]=="BLOCKED")
        check(not r["original_direction_verified"] and not l["author_direction_verified"])
        upper=l["paper_public_upper"]
        check((upper or l["issue_month_end_if_timely"])==r["paper_public_upper"]==
              row.pop("public_no_later_than_conditional"))
        row["publisher_upper"]=upper
        row["issue_only_if_timely"]=None if upper else l["issue_month_end_if_timely"]
    literature.pop("upper_only")
    literature["two_review_publisher_bounds"]=sum(r["publisher_upper"] is not None
                                                  for r in literature["joint"].values())
    literature["issue_only"]=sum(r["issue_only_if_timely"] is not None
                                 for r in literature["joint"].values())
    literature["review_b_markers_including_conditional"]=sum(
        r["paper_public_upper"] is not None for r in b["rows"])
    methods=reconcile(folder)
    check(not any(g['power_pass'] and g['size_pass'] for g in methods['01']['groups']))
    check(not any(g['size_pass'] for g in methods['06']['groups']))
    return dict(total=61,denominator=69,new_economic_trials=0,survivors=0,verified_days=0,
                capital=0,alpha_found=False,return_access=False,wave14_reopened=False,
                disposition="NO_METHOD_QUALIFIED",literature=literature,methods=methods)


if __name__=='__main__':
    print(json.dumps(result(HERE.parent),indent=2,allow_nan=False))
