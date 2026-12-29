"""Capture registration metadata only, never results. Run once from worker layout."""
import hashlib
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent


def capture():
    rows = {}
    for role in sorted(HERE.parents[3].glob('[0-9][0-9]_*')):
        target = 'institutional_backtest/wave12/'+role.name+'/preregistration.json'
        def git(*args):
            return subprocess.check_output(['git','-C',str(role),*args])
        commit = git('log','--reverse','--format=%H','--',target).decode().splitlines()[0]
        blob = git('show',commit+':'+target)
        d = json.loads(blob)
        n = role.name[:2]
        if n in ('06','07','10'):
            ids = []
        elif n=='02':
            ids = [r['id'] for r in d['candidates']]
        else:
            ids = [d.get('candidate_id') or d['id']]
        rows[role.name] = dict(registered=git('show','-s','--format=%cI',commit).decode().strip(),
                               commit=commit,sha256=hashlib.sha256(blob).hexdigest(),ids=ids)
    if len(rows)!=10: raise ValueError("incomplete registration intake")
    return dict(host_utc=datetime.now(timezone.utc).isoformat(),roles=rows)


if __name__=='__main__':
    print(json.dumps(capture(),indent=2))
