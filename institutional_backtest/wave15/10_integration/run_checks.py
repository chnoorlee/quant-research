"""Offline reproducibility of the independent supervisor study."""
from pathlib import Path
import sys
import json
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from oracle15 import report, HERE, checked

if __name__=='__main__':
    for file,digest in json.loads((HERE/'manifest.json').read_text())["sha256"].items():
        if file!=Path(file).name:
            raise ValueError(file)
        checked(HERE/file,digest)
    suite=unittest.defaultTestLoader.discover(str(HERE),pattern="test_oracle15.py")
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if result.testsRun!=7 or not result.wasSuccessful() or result.skipped:
        raise SystemExit(1)
    expected=json.loads((HERE/'oracle.json').read_text())
    if report()!=expected:
        raise ValueError('simulation drift')
    print(json.dumps(dict(tests=result.testsRun, synthetic_cells=60, economic_trials=0,
                          return_access=False, alpha_found=False)))
