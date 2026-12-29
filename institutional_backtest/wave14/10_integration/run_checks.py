"""Offline Wave 14 only. No acquisition, prior return replay, import or market input."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from gate14 import HOME, pinned, require, policy, unique

BOOT="""
import sys, os, unittest, runpy
def guard(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.system', 'os.spawn')):
        raise RuntimeError('offline audit')
    if event == 'open' and isinstance(args[0], (str,bytes)):
        name=os.fsdecode(args[0]).lower()
        if name.endswith(('.parquet','.feather','.csv','.arrow','.zip','.xlsx','.pdf')) or 'predictorlsretwide' in name:
            raise RuntimeError('sealed input')
sys.addaudithook(guard)
sys.path.insert(0,os.getcwd())
if sys.argv[1]=='tests':
    suite=unittest.defaultTestLoader.discover('.')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or not result.testsRun:
        raise SystemExit(1)
    print(result.testsRun)
else:
    sys.argv=sys.argv[1:]
    runpy.run_path(sys.argv[0],run_name='__main__')
"""


def run(folder,*args):
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(PATH=os.defpath, HOME=tmp, TMPDIR=tmp, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        return subprocess.check_output([sys.executable,"-I","-B","-c",BOOT,*args],
                                       env=env,cwd=folder,timeout=120)


def main():
    policy()
    data=json.loads((HOME/"manifest.json").read_bytes(),object_pairs_hook=unique)
    for rel,h in data["sha256"].items():
        require(Path(rel).name==rel,"unsafe path")
        pinned(HOME/rel,h)
    from referee14 import verify
    folders=verify()
    folders["10"]=HOME
    counts={k:int(run(folder,"tests")) for k,folder in sorted(folders.items())}
    require(counts==data["tests"],"test inventory")
    require(run(folders["06"],"audit14.py","--integrated")==
            (folders["06"]/"cross_check.json").read_bytes(),"joint review drift")
    try:
        run(folders["06"],"audit14.py","--require-access")
    except subprocess.CalledProcessError as exc:
        require(exc.returncode==2 and exc.output==(folders["06"]/"evidence.json").read_bytes(),
                "unexpected refusal")
    else:
        raise ValueError("unexpected access")
    for role, script, expected in [
            ("02","review_a.py","decisions.json"),
            ("03","review_b.py","decisions.json"),
            ("06","audit14.py","evidence.json"),
            ("06","null14.py","null_results.json"),
            ("01","synthetic_check.py","synthetic_audit.json"),
            ("10","gate14.py","design.json"),
            ("10","null_size14.py","calibration.json"),
            ("10","gaussian14.py","analytic.json"),
            ("10","referee14.py","global_ledger.json")]:
        require(run(folders[role],script)==(folders[role]/expected).read_bytes(),expected)
    print(json.dumps(dict(counts=counts,passed=sum(counts.values()),return_access=False,
                          economic_tests=0,alpha_found=False)))


if __name__=="__main__":
    main()
