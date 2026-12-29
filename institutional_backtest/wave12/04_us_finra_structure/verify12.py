"""Offline reproducibility check. Does not fetch, write, or read local raw inputs."""
import json
from pathlib import Path
from capture12 import HERE, sha
from cadence12 import compare
from registry12 import plan
from probe12 import probes


def verify():
    manifest = json.loads((HERE/'manifest.json').read_text())
    for filename, expected in manifest['sha256'].items():
        if Path(filename).name != filename or sha((HERE/filename).read_bytes())!=expected:
            raise ValueError('artifact digest')
    for filename, actual in [('after.json',probes()),('prospective_plan.json',plan()),
                             ('cadence_audit.json',compare())]:
        if actual!=json.loads((HERE/filename).read_text()):
            raise ValueError('replay mismatch')
    print('offline file digests and three replays matched')


if __name__=='__main__':
    verify()
