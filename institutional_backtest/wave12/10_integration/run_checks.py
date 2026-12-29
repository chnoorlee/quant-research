"""Reproduce the public-only review. No downloads or market-data caches."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from accept12 import HERE, load, report, verify
from review12 import pinned, require

# Defense in depth for known test paths. An audit hook is not a security sandbox.
BOOT = """
import os, sys, unittest, runpy
def offline(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.system', 'os.spawn')):
        raise RuntimeError('offline only')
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
    def run(role, *args, status=0):
        with tempfile.TemporaryDirectory() as tmp:
            p = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", BOOT, *args],
                               cwd=dirs[role], env={"PATH": os.defpath, "HOME": tmp, "TMPDIR": tmp},
                               capture_output=True, timeout=90)
        sys.stderr.buffer.write(p.stderr)
        require(p.returncode == status, f"failed {role} {args}")
        return p.stdout

    own = load(HERE/"manifest.json")
    for k, sha in own["files"].items():
        require(Path(k).name == k, "manifest path")
        pinned(HERE/k, sha)
    dirs = verify()
    dirs["10"] = HERE
    require(report() == load(HERE/"global_ledger.json"), "report changed")
    counts = {k: int(run(k, "tests")) for k in sorted(dirs)}
    require(counts == own["tests"], "test count drift")
    run("03", "recheck.py", "--verify")
    run("04", "verify12.py")
    require(json.loads(run("05", "receipt_check.py"))["missing"] == 72, "unexpected receipts")
    run("06", "audit12.py", "--require-admission", status=2)
    for role, cmd, expected in (
        ("06", ["audit12.py", "--integrated"], "evidence.json"),
        ("07", ["source12.py"], "evidence.json"),
        ("08", ["cn12.py", "--synthetic"], "results.json"),
        ("08", ["stress12.py", "--synthetic"], "stress.json"),
        ("09", ["cn12.py"], "result.json"),
        ("10", ["intake.py", "--verify", "merged"], "intake_report.json"),
        ("10", ["capacity12.py"], "decision.json"),
        ("10", ["accept12.py"], "global_ledger.json"),
    ):
        require(run(role, *cmd) == (dirs[role]/expected).read_bytes(), "replay " + role + expected)
    print(json.dumps({"tests": counts, "passed": sum(counts.values()), "alpha_found": False,
                      "verified_prospective_days": 0, "promotion": "HALT"}))


if __name__ == "__main__":
    main()
