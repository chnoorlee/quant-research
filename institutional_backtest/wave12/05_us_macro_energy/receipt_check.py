"""Offline preflight only. A structurally valid file cannot authorize research."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from collect_bls import MONTHS


def utc(value):
    if not isinstance(value,str) or not value.endswith('Z'):
        raise ValueError('UTC Z timestamp required')
    dt = datetime.fromisoformat(value[:-1]+'+00:00')
    if dt.tzinfo!=timezone.utc:
        raise ValueError('not UTC')
    return dt


def check(row, chain):
    """Check a single reference month. External trust and calendar checks still required."""
    if row['month'] not in MONTHS or chain['month']!=row['month']:
        raise ValueError('wrong reference month')
    # Compare canonical ASCII identifiers. Never infer independence from display names.
    ids = (chain["source"], chain["witness"])
    if (not all(type(v) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", v)
                for v in ids) or ids[0].casefold() == ids[1].casefold()):
        raise ValueError("distinct canonical source and witness IDs required")
    deadline = utc(chain['decision'])
    embargo = datetime.fromisoformat(row['embargo_utc'])
    if deadline<=embargo:
        raise ValueError('premature decision')
    versions = chain['versions']
    if not versions:
        raise ValueError('missing first version')
    seen = set()
    prev, previous_public, previous_received = None, None, None
    for i,v in enumerate(versions):
        sha = v['sha256']
        if not re.fullmatch('[0-9a-f]{64}',sha) or sha in seen or v['replaces']!=prev:
            raise ValueError('broken version chain')
        issued, received = utc(v['published']), utc(v['received'])
        if issued<embargo or received<issued:
            raise ValueError('embargo or arrival anomaly')
        if i==0:
            if received>=deadline or type(v['change_tenths']) is not int or v['change_tenths']!=row['change_tenths']:
                raise ValueError('late or conflicting first print')
        elif issued<=previous_public or received<=previous_received or issued<deadline:
            raise ValueError('ordering or pre-decision correction requires review')
        if v['witness_sha256']!=sha:
            raise ValueError('witness mismatch')
        seen.add(sha)
        prev,previous_public,previous_received = sha,issued,received
    return 'STRUCTURE_ONLY'


def preflight(rows, chains):
    by_month = {c['month']:c for c in chains}
    if len(by_month)!=len(chains) or set(by_month)-set(MONTHS):
        raise ValueError('duplicate or unknown month')
    missing = [m for m in MONTHS if m not in by_month]
    if [r['month'] for r in rows]!=MONTHS:
        raise ValueError('incomplete archive')
    for row in rows:
        if row['month'] in by_month:
            check(row,by_month[row['month']])
    return dict(missing=len(missing),structurally_checked=len(chains),
                authenticated=False,performance_allowed=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--chains',type=Path)
    args = parser.parse_args()
    provided = json.loads(args.chains.read_text()) if args.chains else []
    print(json.dumps(preflight(json.loads(Path('audit.json').read_text())['rows'],provided)))
