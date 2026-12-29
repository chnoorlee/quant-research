"""Coverage audit. No market data, account data or per-security exports."""
from verify_sec12 import cross_check, gates
import csv
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from fetch_sec12 import ROOT, CACHE, NAMES, URL, sha

KEY = 'ACCESSION_NUMBER'
PLAN = 'W12_02_plan_flag'
DIRECTOR = 'W12_02_director_alignment'
Q = ('Q2','Q3')


def records(z, table):
    with io.TextIOWrapper(z.open(table+'.tsv'),encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream,delimiter='\t',quoting=csv.QUOTE_NONE)
        if len(set(reader.fieldnames)) != len(reader.fieldnames) or KEY not in reader.fieldnames:
            raise ValueError('header mismatch')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError('ragged '+table+' line '+str(reader.line_num))
            yield row


def positive(x):
    try:
        n = Decimal(x)
        return n.is_finite() and n>0
    except InvalidOperation:
        return False


def cik(s):
    if re.fullmatch(r'[0-9]{1,10}',s):
        return s.lstrip('0') or None


def common(r):
    title = r['SECURITY_TITLE'].strip().lower()
    return r['DIRECT_INDIRECT_OWNERSHIP']=='D' and bool(re.search(r'\bcommon stock\b|^common$',title))


def sale(r):
    return (common(r) and r['TRANS_CODE']=='S' and r['TRANS_ACQUIRED_DISP_CD']=='D'
            and positive(r['TRANS_SHARES']) and positive(r['TRANS_PRICEPERSHARE']))


def classify_director(flag, any_holding, direct):
    if flag=='1' and not any_holding and not direct:
        return 'control'
    if flag=='0' and direct and any_holding:
        return 'flagged'
    return 'unknown'


def classify_plan(flag):
    return {'1':'flagged','0':'control'}.get(flag,'unknown')


def linked(r, mentions):
    # Match literal footnote IDs only within the same accession.
    return any((r[KEY], fid) in mentions for name, value in r.items()
               if name.endswith('_FN') for fid in re.findall(r'\bF[0-9]+\b',value))


def read_quarter(z, quarter, seen):
    stats = Counter()
    subs, owners = {}, defaultdict(set)
    holds, direct, sales = set(),set(),set()
    derivative, diagnostics = set(),Counter()
    activity, linked_sales, sale_rows = Counter(),Counter(),Counter()
    for r in records(z,'SUBMISSION'):
        k = r[KEY]
        typ = r['DOCUMENT_TYPE']
        if typ in ('3/A','4/A'):
            stats['excluded_'+typ] += 1
            continue
        if typ not in ('3','4'):
            continue
        day = datetime.strptime(r['FILING_DATE'],'%d-%b-%Y').date()
        if day.year!=2026 or not 4<=day.month<=9:
            stats['outside'] += 1
            continue
        issuer = cik(r['ISSUERCIK'])
        if not issuer or not re.fullmatch('[0-9]{10}-[0-9]{2}-[0-9]{6}',k):
            stats['invalid_key'] += 1
            continue
        info = (typ,issuer,day,r['AFF10B5ONE'],r['NO_SECURITIES_OWNED'])
        if k in seen:
            if seen[k]!=info:
                raise ValueError('conflicting accession')
            stats['repeated_key'] += 1
            continue
        seen[k] = subs[k] = info
        stats['original_'+typ] += 1
        if 'Q'+str((day.month+2)//3)!=quarter:
            stats['spillover'] += 1
    for r in records(z,'REPORTINGOWNER'):
        if r[KEY] in subs:
            owners[r[KEY]].add((cik(r['RPTOWNERCIK']),r['RPTOWNER_RELATIONSHIP']))
    for table in ('DERIV_HOLDING','NONDERIV_HOLDING'):
        for r in records(z,table):
            k = r[KEY]
            if k not in subs:
                continue
            holds.add(k)
            if table=='DERIV_HOLDING':
                derivative.add(k)
            if table=='NONDERIV_HOLDING' and common(r) and positive(r['SHRS_OWND_FOLWNG_TRANS']):
                direct.add(k)
    mentions = {(r[KEY],r['FOOTNOTE_ID']) for r in records(z,'FOOTNOTES')
                if re.search(r'10b5[\s\-–]*1\b',r['FOOTNOTE_TXT'],re.I)}
    for table in ('DERIV_TRANS','NONDERIV_TRANS'):
        for r in records(z,table):
            k = r[KEY]
            if k not in subs:
                continue
            activity[k] += 1
            if table=='NONDERIV_TRANS' and sale(r):
                sales.add(k)
                sale_rows[k] += 1
                linked_sales[k] += int(linked(r,mentions))
    events = []
    for k,(typ,issuer,day,aff,no_sec) in subs.items():
        persons = {owner for owner,_ in owners[k]}
        if len(persons)!=1 or None in persons:
            stats['ambiguous_owner_'+typ] += 1
            continue
        if typ=='4' and k in sales:
            stats['aff_'+aff] += 1
            if aff=='1':
                diagnostics['flagged_multi_transaction_forms'] += int(activity[k]>1)
                diagnostics['flagged_sales_rows'] += sale_rows[k]
                diagnostics['flagged_rows_linked_mention'] += linked_sales[k]
                diagnostics['flagged_forms_all_sales_linked_mention'] += int(linked_sales[k]==sale_rows[k])
            if aff=='0':
                diagnostics['zero_forms_any_linked_mention'] += int(linked_sales[k]>0)
            events.append((PLAN,issuer,day,aff))
        elif typ=='3' and {role for _,role in owners[k]}=={'Director'}:
            arm = classify_director(no_sec,k in holds,k in direct)
            stats['director_'+arm] += 1
            if arm=='flagged':
                diagnostics['director_with_derivatives'] += int(k in derivative)
            events.append((DIRECTOR,issuer,day,arm))
    return stats,events,diagnostics


def coverage(events, mechanism):
    groups = defaultdict(set)
    for m,c,d,x in events:
        if mechanism==m:
            groups[c,d].add(classify_plan(x) if m==PLAN else x)
    earlier = set()
    results = {}
    for q in Q:
        used, daily, invalid = {}, Counter(),Counter()
        for (c,d),labels in sorted(groups.items()):
            if 'Q'+str((d.month+2)//3)!=q:
                continue
            if 'unknown' in labels or len(labels)!=1:
                invalid['unknown' if 'unknown' in labels else 'mixed'] += 1
                continue
            arm = next(iter(labels))
            daily[arm] += 1
            used.setdefault(c,(arm,d))
        out = dict(unclassified=invalid, all_classifiable_days=daily)
        for arm in ('flagged','control'):
            cases = {c:d for c,(a,d) in used.items() if a==arm}
            new = {c:d for c,d in cases.items() if c not in earlier}
            out[arm] = dict(first_issuers=len(cases),disjoint_issuers=len(new),
                            disjoint_filing_dates=len(set(new.values())))
        results[q] = out
        earlier.update(used)
    return results


def schema_audit(z):
    """Detect whether necessary clocks can be recovered from table headers."""
    fields = {}
    for path in sorted(z.namelist()):
        if not path.endswith('.tsv'):
            continue
        with z.open(path) as f:
            columns = f.readline().decode('utf-8-sig').rstrip().split('\t')
        fields[path] = columns
    return dict(submission_dates=[n for n in fields['SUBMISSION.tsv'] if 'DATE' in n],
                clock_fields=[(path,n) for path,cols in fields.items() for n in cols
                              if re.search('DISSEM|ACCEPT|TIMESTAMP|PUBLISH|PUBLIC_TIME',n)],
                plan_fields=[(path,n) for path,cols in fields.items() for n in cols if '10B5' in n],
                permanent_security_id_fields=[(path,n) for path,cols in fields.items() for n in cols
                                              if re.search('PERMNO|ISIN|CUSIP|FIGI',n)])


def run():
    log = [json.loads(line) for line in (ROOT/'sources.jsonl').read_text().splitlines()]
    frozen = {r['url']:r['sha256'] for r in log if 'sha256' in r}
    archives, seen, events = {},{},[]
    audit, schema = {},{}
    for q,name in zip(Q,NAMES,strict=True):
        path = CACHE/name
        if sha(path)!=frozen[URL+name]:
            raise ValueError('input drift')
        with zipfile.ZipFile(path) as z:
            schema[q] = schema_audit(z)
            archives[q], part, audit[q] = read_quarter(z,q,seen)
            events.extend(part)
    primary = {k:coverage(events,k) for k in (PLAN,DIRECTOR)}
    exposed = {c for _,c,d,_,_ in seen.values() if d.month<=6}
    strict = cross_check(events,primary,exposed)
    return dict(archives=archives,coverage=primary,diagnostics=audit,schema=schema,
                q3_excluding_all_q2_issuers=strict,sql_agreement=True,gates=gates(primary),
                decision='DATA_BLOCKED',performance=None)


if __name__=='__main__':
    print(json.dumps(run(),indent=2,sort_keys=True))
