"""Clean checkout verification, run with the Wave 9/10 Python 3.12 environment."""
import subprocess
import sys
from confirm import HERE, inventory, ledger, read, replay, require


def main():
    if not __debug__:
        raise RuntimeError("Optimized mode disables assertions in source readers")
    folders = inventory()
    for folder in folders:
        print(folder.name, flush=True)
        subprocess.run([sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-ra"],
                       cwd=folder, check=True)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "-v"], cwd=HERE, check=True)
    require(ledger() == read(HERE / "global_ledger.json"), "global ledger drift")
    replay()
    print("Offline review passed. Capital disabled.")


if __name__ == "__main__":
    main()
