"""Integrated offline review. Run with -I -B from any cwd."""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from director16 import HERE, read as checked, require as check, unique


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)

BOOT="""
import sys, os, runpy, unittest
def guard(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.system','os.spawn')):
        raise RuntimeError('offline')
    if event=='open' and isinstance(args[0], (str,bytes)):
        p=os.fsdecode(args[0]).lower()
        if p.endswith(('.parquet','.csv','.zip','.pdf','.xlsx','.feather','.arrow')):
            raise RuntimeError('sealed')
sys.addaudithook(guard)
sys.path.insert(0,os.getcwd())
sys.argv=sys.argv[1:]
if sys.argv[0]=='tests':
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover('.'))
    if not r.wasSuccessful() or r.skipped or not r.testsRun:
        raise SystemExit(1)
    print(r.testsRun)
else:
    runpy.run_path(sys.argv[0],run_name='__main__')
"""


def run(path,*args):
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(PATH=os.defpath,HOME=tmp,TMPDIR=tmp,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
        return subprocess.check_output([sys.executable,"-I","-B","-c",BOOT,*args],
                                       cwd=path,env=env,timeout=300)


def main():
    if sys.argv[1:]:
        raise SystemExit("no arguments accepted")
    manifest=read(HERE/"manifest.json")
    for name,digest in manifest["sha256"].items():
        check(name==Path(name).name)
        checked(HERE/name,digest)
    folders={"10":HERE}
    for name,item in read(HERE/"peers.json").items():
        check(Path(name).name==name)
        folder=HERE.parent/name
        check(not folder.is_symlink())
        for f,digest in item["sha256"].items():
            check(f==Path(f).name)
            checked(folder/f,digest)
        folders[name[:2]]=folder
    counts={k:int(run(p,"tests")) for k,p in folders.items()}
    check(counts==manifest['tests'])
    jobs=[('01','graph.json','metadata16.py'),('01','synthetic_audit.json','synthetic16.py'),
          ('02','graph.json','grouping16.py'),('02','fragility.json','challenge16.py'),
          ('06','evidence.json','audit16.py'),('10','global_ledger.json','director16.py'),
          ('10','envelope.json','envelope16.py'),('10','cross_check.json','review16.py')]
    for k,expected,*args in jobs:
        data=run(folders[k],*args)
        if data != (folders[k]/expected).read_bytes():
            raise ValueError(f"replay drift {k}/{expected}")
        print("MATCH",k,expected,flush=True)
    print(json.dumps(dict(tests=counts,passed=sum(counts.values()),replays=len(jobs),
                          return_access=False,registered=1,empirical_tests=0,
                          alpha_found=False)))


if __name__=="__main__":
    main()
