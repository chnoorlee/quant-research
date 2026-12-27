from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from institutional_backtest.paper_trade import initialize_paper_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a no-order prospective A/B target snapshot")
    parser.add_argument("--base-config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--protocol", type=Path, default=ROOT / "paper_trade_protocol.yaml")
    args = parser.parse_args()
    snapshot = initialize_paper_snapshot(args.base_config, args.protocol)
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
