"""Independent no-return audit. Reads only pinned metadata. Never returns an authorization."""
import argparse
import json
import math
from statistics import NormalDist
from pool14 import HERE, PLAN, POLICY, FILE_SHA, pinned, require, unique
from census14 import digest
from metadata14 import BASE, FILE, TAG

IB=HERE.parents[1]
TAG_COMMIT='dd1054254c4501776432caa6d7ce5ecd9586f6a9'
MAIN_COMMIT='ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40'
INPUTS={
    'provenance.json':'cd059461dc48cb938d4834ebf59a5af751b3e3b4919ec9fc5debdd09b2f18b48',
    'attribution.json':'0c36cf4273f557bb8ecf9ef0be41a0e55603db31ef3d8e55eb28656ef0ccff75',
    'census.json':'f69cb57e3a29db92777c5153c6c311070c62d49fec1dd270892e8dd39a4ac729',
    'null_results.json':'7a4fbbb7f1432d75ebb62ffaa245ab774b3fe187fe9f36f23f6d01c5e115d096'
}


def license_check(tag,main):
    for obj,ref,commit in ((tag,TAG,TAG_COMMIT),(main,'main',MAIN_COMMIT)):
        row=obj['pointer']
        require(row['source']==f'{BASE}/raw/{ref}/{FILE}' and row['commit']==commit,'branch')
        require(row['matches'] is True and row['oid']==FILE_SHA and row['size']==1439671
                and row['status']==200 and row['bytes']==132,'pointer mismatch')
    card=main['card']
    require(card['commit']==MAIN_COMMIT and card['status']==200,'unbound card')
    for flag in ('cc_by_4','exact_file','tag','data_license_sentence','license_link','publication'):
        require(card[flag] is True,'attribution missing')
    return dict(tag_card_status=tag['card']['status'],publisher_license='CC BY 4.0',
                pointer_agreement=True,upstream_independent_clearance=False,
                panel_rehashed_this_wave=False,real_data_permission=False)


def design(attempts=1):
    require(type(attempts) is int and attempts>0,'no refund')
    denominator=68+max(attempts,1)
    z=NormalDist().inv_cdf(1-.05/denominator)
    spans=[]
    for start,end in ((2009,2015),(2016,2020),(2021,2025)):
        n=12*(end-start+1)-4
        spans.append(dict(first=f'{start}-05',last=f'{end}-12',scored=n,
                          hac_pairs_at_lag6=n-6,mean_over_long_run_sd_strict=round(z/math.sqrt(n),8)))
    return dict(spans=spans,raw_p_strict='1/'+str(20*denominator),z_strict=round(z,9),
                overflow=attempts>1,required_cells=204*20,
                stress_l1_increment_bp=15,fixed_monthly_drag_bp='100/12')


def spans(a,b):
    matched=0
    for region,sha in a.items():
        if region=='60095-65671':
            continue  # The readers chunked the footer differently.
        start,end=map(int,region.split('-'))
        require(b.get(str((start,end+1)))==sha,'metadata range mismatch')
        matched+=1
    require(matched==5,'missing field ranges')
    return matched


def cross_check(a,decisions,b,right,ranges):
    # Project independently pulled bibliography only. No performance or availability screen.
    require(b['metadata_fields']==['Acronym','Year','SampleEndYear','Sign'],'bibliography fields')
    other=sorted([n,y,end] for n,y,end,sign in b['metadata'])
    require(a==other and len(a)==212,'cross-reader metadata disagreement')
    ids=[r[0] for r in a]
    require(sorted(set(ids))==ids and digest(ids)=='f3ac66605127e6167e687be60bbb0a55611e303c44a58e2738b87419050287e3','inventory')
    require(decisions['eligible']==[] and decisions['stop'] is True,'reconcile changed decision')
    require([r[0] for r in decisions['rows']]==ids,'missing decision')
    require(right['status']=='STOP_BEFORE_RETURNS' and right['eligible']==[] and
            right['confirmed_mechanisms']==0 and sorted(right['records'])==ids,'review B drift')
    for (name,y,m),(_,status,reasons) in zip(a,decisions['rows']):
        other_decision=right['records'][name]
        require(other_decision['state']==('EXCLUDE_YEAR' if max(y,m)>2007 else 'BLOCKED') and
                (other_decision.get('reason') or other_decision.get('gaps')),'disagreeing veto')
        require(status==('YEAR_VETO' if max(y,m)>2007 else 'BLOCKED') and reasons,'decision mismatch')
    return dict(catalogue_sha=digest(a),matched_bibliography=len(a),
                year_veto=sum(max(y,m)>2007 for _,y,m in a),a_certified=0,b_certified=0,unresolved_both=139,
                shared_ranges_verified=spans(ranges,b["sha256_by_exclusive_span"]),
                independent_joint_upper_bound=0,return_access=False)


BRIDGE={
 '02_osap_metadata_review_a/catalogue.json':'1b0c431568b22c25ca851920616a6d36cbac9134f950a9461cdc2691b62677d5',
 '02_osap_metadata_review_a/decisions.json':'384df68a8c17764aadda91f55b68b7b2bb99f6ad23005c4a3f3ae1caae7f0636',
 '03_osap_metadata_review_b/metadata.json':'162b83b8c6c192322473505fab2f5321ed53176901b54c3970c1fd204e04e184',
 '03_osap_metadata_review_b/decisions.json':'f4cffcb1b6917c6b82fac3f2cbddf664bb65d5f0e519f213355c2df4c1ec67c2',
 '02_osap_metadata_review_a/ranges.json':'3314c242c51b5aa76433912f6d43c817b28793afdc14625f2d4e688eac1e62e5',
 '10_integration/preregistration.json':POLICY
}


def reconcile(separate=False):
    docs=[]
    for filename,pin in BRIDGE.items():
        base=HERE.parent
        if separate:
            base=HERE.parents[3]/filename.split('/')[0]/'institutional_backtest/wave14'
        docs.append(json.loads(pinned(base/filename,pin),object_pairs_hook=unique))
    require(docs[-1]['bonferroni']==69 and docs[-1]['file_sha256']==FILE_SHA,'supervisor policy')
    return cross_check(*docs[:-1])


def audit():
    pinned(IB/'wave13/10_integration/NEXT_STUDY.md',PLAN)
    inputs={k:json.loads(pinned(HERE/k,h),object_pairs_hook=unique) for k,h in INPUTS.items()}
    c=inputs['census.json']
    return dict(license=license_check(inputs['provenance.json'],inputs['attribution.json']),
                census=c['documentation_names'],year_screen_upper=c['year_screen_upper'],
                trial='W14_OSAP_REVERSAL_3_SKIP_1',trials_added_by_06=0,
                design=design(),synthetic_only=inputs['null_results.json']['simulations'],
                status='BLOCKED',return_access=False,verified_days=0,capital=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--require-access',action='store_true')
    parser.add_argument('--integrated',action='store_true')
    parser.add_argument('--separate',action='store_true')
    args=parser.parse_args()
    print(json.dumps(reconcile(args.separate) if args.separate or args.integrated else audit(),indent=2,sort_keys=True))
    raise SystemExit(2 if args.require_access else 0)
