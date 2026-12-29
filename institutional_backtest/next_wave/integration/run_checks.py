"""Use the Wave 9 Python 3.12 environment. No network retrieval or market orders."""
from pathlib import Path
import subprocess
import sys
import json

from review import summarize


def main():
    wave = Path(__file__).resolve().parent.parent
    report = summarize(complete=True)
    for rows in report["markets"].values():
        for row in rows:
            print(row["role"], flush=True)
            # Workers use same-named local modules, e.g. study, audit and fetch.
            subprocess.run([sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider",
                            "-ra"], cwd=wave / row["role"], check=True)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "integration"],
                   cwd=wave, check=True)
    if summarize(complete=True) != report:
        raise ValueError("review changed during tests")
    stored = json.loads((wave / "integration" / "ledger.json").read_bytes())
    if stored != report:
        raise ValueError("incremental ledger drift")


if __name__ == "__main__":
    main()
