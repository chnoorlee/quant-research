"""Integrated offline review. Run with -I -B from any cwd. --full replays all seeds."""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from oracle15 import HERE, checked
from recount15 import read, check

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
    if sys.argv[1:] not in ([],["--full"]):
        raise SystemExit("only --full accepted")
    folders={"10":HERE}
    for name,item in read(HERE/"peers.json").items():
        check(Path(name).name==name)
        folder=HERE.parent/name
        check(not folder.is_symlink())
        for f,digest in item["sha256"].items():
            check(f==Path(f).name)
            checked(folder/f,digest)
        folders[name[:2]]=folder
    check(json.loads(run(HERE,'run_checks.py'))['tests']==7)
    counts=dict((k,int(run(p,'tests'))) for k,p in folders.items() if k!="10")
    counts["10"]=7
    check(counts==read(HERE/'manifest.json')['tests'])
    jobs=[('02','decisions.json','bounds15a.py'), ('03','evidence.json','audit_b15.py'),
          ('06','evidence.json','audit15.py'), ('10','global_ledger.json','reconcile15.py')]
    if sys.argv[1:]:
        jobs += [('01','results.json','calibration.py'),
                 ('06','stage0.json','challenge15.py','--stage','0'),
                 ('06','stage1.json','challenge15.py','--stage','1')]
    for k,expected,*args in jobs:
        data=run(folders[k],*args)
        if data != (folders[k]/expected).read_bytes():
            raise ValueError(f"replay drift {k}/{expected}")
        print("MATCH",k,expected,flush=True)
    print(json.dumps(dict(tests=counts,passed=sum(counts.values()),full=bool(sys.argv[1:]),
                          synthetic_cells=1948,return_access=False,economic_trials=0,
                          alpha_found=False)))


if __name__=="__main__":
    main()
