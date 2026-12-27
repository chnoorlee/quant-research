from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from institutional_backtest.research_ledger import build_research_ledger


if __name__ == "__main__":
    ledger = build_research_ledger(ROOT)
    print(json.dumps(ledger, ensure_ascii=False, indent=2))
