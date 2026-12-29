"""Offline synthetic suite only. Run in a clean checkout."""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(folder, *args):
    # -I on the parent does not isolate child interpreters or tempfile.
    with tempfile.TemporaryDirectory() as scratch:
        env = {"PATH": os.defpath, "TMPDIR": scratch, "HOME": scratch}
        return subprocess.check_output([sys.executable, "-I", "-B", *args],
                                       cwd=folder, env=env)


def main():
    for prefix in ("01", "06", "07", "10"):
        folder, = ROOT.glob(prefix + "_*")
        m = json.loads((folder/"manifest.json").read_bytes())
        for name, digest in m["sha256"].items():
            if Path(name).name != name or hashlib.sha256((folder/name).read_bytes()).hexdigest() != digest:
                raise ValueError("manifest drift")
        run(folder, "-m", "unittest", "discover", "-s", ".", "-v")
        if prefix == "06":
            if run(folder,"test_custody06.py") != (folder/"evidence.json").read_bytes():
                raise ValueError("signature fixture drift")
        if prefix == "07":
            if run(folder,"synthetic_demo.py") != (folder/"synthetic_evidence.json").read_bytes():
                raise ValueError("CN synthetic drift")
        if prefix == "10":
            if run(folder,"offline.py","--synthetic") != (folder/"synthetic.json").read_bytes():
                raise ValueError("control drift")
            run(folder,"local_run.py","--synthetic")
    print("SYNTHETIC_ONLY entitlement=unknown verified_days=0 export=false")


if __name__ == "__main__":
    main()
