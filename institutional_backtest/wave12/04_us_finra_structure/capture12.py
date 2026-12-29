"""One bounded public government archive check. Never poll. No API."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
URL = 'https://www.cftc.gov/files/dea/history/deacot2026.zip'
CACHE = HERE/'.private'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def capture():
    CACHE.mkdir(exist_ok=True)
    path = CACHE/'archive.bin'
    with path.open('xb') as out:
        start = datetime.now(timezone.utc)
        run = subprocess.run(['curl','-q','-sS','--max-time','45','--max-filesize','16000000',
                              '-w','\n%{http_code}',URL],capture_output=True)
        end = datetime.now(timezone.utc)
        body, _, status = run.stdout.rpartition(b'\n')
        out.write(body)
    receipt = dict(url=URL, start=start.isoformat(), end=end.isoformat(),
                   http=status.decode(), curl=run.returncode, size=len(body), sha256=sha(body))
    with (CACHE/'receipt.json').open('x') as f:
        json.dump(receipt,f,indent=2)
    print(receipt)


if __name__ == '__main__':
    capture()
