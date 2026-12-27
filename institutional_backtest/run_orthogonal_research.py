from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from institutional_backtest.orthogonal_research import run_orthogonal_research


def main() -> None:
    parser = argparse.ArgumentParser(description="Run preregistered orthogonal OHLCV research")
    parser.add_argument("--base-config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--protocol", type=Path, default=ROOT / "orthogonal_config.yaml")
    args = parser.parse_args()
    result = run_orthogonal_research(args.base_config, args.protocol)
    print(
        json.dumps(
            {
                "verdict": result["verdict"],
                "historical_survivor": result["historical_survivor"],
                "selected_by_development_only": result["selected_by_development_only"],
                "batch_pbo": result["batch_pbo"]["pbo"],
                "report": str(ROOT / "results" / "orthogonal_research" / "orthogonal_report.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
