from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from institutional_backtest.pipeline import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the institutional yfinance backtest")
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--refresh-data", action="store_true")
    args = parser.parse_args()
    payload = run_pipeline(args.config, refresh_data=args.refresh_data)
    print(
        json.dumps(
            {
                "verdict": payload["verdict"],
                "production_status": payload["production_status"],
                "vectorbt_sharpe": payload["headline_metrics"]["vectorbt_full"]["sharpe"],
                "test_sharpe": payload["split_metrics"]["test"]["sharpe"],
                "engine_parity": payload["engine_parity"],
                "report": str(ROOT / "results" / "backtest_report.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
