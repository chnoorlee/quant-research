"""Merged checkout only. Use isolated child interpreters and pinned public summaries."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accept13 import HOME, verify, check, pin_bytes, read, report

BOOT = """
import os, sys, unittest, runpy
def offline(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.system', 'os.spawn')):
        raise RuntimeError('offline checks only')
sys.addaudithook(offline)
sys.path.insert(0, os.getcwd())
if sys.argv[1]=='tests':
    suite = unittest.defaultTestLoader.discover('.')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or not result.testsRun:
        raise SystemExit(1)
    print(result.testsRun)
else:
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name='__main__')
"""


def main():
    own = read(HOME,"manifest.json")
    for file, expected in own["sha256"].items():
        check(Path(file).name == file, "path escape")
        pin_bytes(HOME/file, expected)
    dirs = verify()
    dirs["10"] = HOME
    for folder, sha in read(dirs["06"],"manifest.json")["peer_preregistration_sha256"].items():
        pin_bytes(HOME.parent/folder/"preregistration.json",sha)
    check(report()==read(HOME,"global_ledger.json"), "summary drift")

    def run(role,*args,status=0):
        with tempfile.TemporaryDirectory() as tmp:
            job = subprocess.run([sys.executable,"-I","-B","-c",BOOT,*args], cwd=dirs[role],
                                 env={"PATH":os.defpath,"HOME":tmp,"TMPDIR":tmp},
                                 stdout=subprocess.PIPE,timeout=90)
        check(job.returncode==status, role+str(args))
        return job.stdout

    counts = {role:int(run(role,"tests")) for role in dirs}
    check(counts==own["tests"], "counts drift")
    run("06","viability13.py","--require-stock",status=2)
    for role, cmd, expected in (
        ("04",["observe13.py","--plan"],"check_times.json"),
        ("06",["viability13.py"],"evidence.json"),
        ("07",["gate13.py"],"result.json"),
        ("07",["sensitivity13.py"],"design.json"),
        ("10",["observe13.py"],"slots.json"),
        ("10",["agenda13.py"],"agenda.json"),
        ("10",["accept13.py"],"global_ledger.json"),
    ):
        check(run(role,*cmd)==(dirs[role]/expected).read_bytes(),role+" "+expected)
    print(json.dumps(dict(tests=counts,passed=sum(counts.values()),alpha_found=False,
                          stock_tests=0,verified_prospective_days=0)))


if __name__ == "__main__":
    main()
