from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from institutional_backtest.tailrisk_research import run_tailrisk_research


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run preregistered Cboe SKEW/VVIX tail-risk research"
    )
    parser.add_argument("--config", type=Path, default=ROOT / "tailrisk_config.yaml")
    parser.add_argument("--refresh-market-data", action="store_true")
    parser.add_argument("--refresh-signal-data", action="store_true")
    args = parser.parse_args()
    result = run_tailrisk_research(
        args.config,
        refresh_market_data=args.refresh_market_data,
        refresh_signal_data=args.refresh_signal_data,
    )
    print(
        json.dumps(
            {
                "verdict": result["verdict"],
                "historical_survivor": result["historical_survivor"],
                "selected_by_development_only": result[
                    "selected_by_development_only"
                ],
                "batch_pbo": result["batch_pbo"]["pbo"],
                "report": str(
                    ROOT / "results" / "tailrisk_research" / "tailrisk_report.md"
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
