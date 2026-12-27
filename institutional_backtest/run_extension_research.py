from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from institutional_backtest.extension_research import run_extension_research


def main() -> None:
    parser = argparse.ArgumentParser(description="Run preregistered strategy extension research")
    parser.add_argument("--base-config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--extension-config", type=Path, default=ROOT / "extension_config.yaml")
    args = parser.parse_args()
    payload = run_extension_research(args.base_config, args.extension_config)
    print(
        json.dumps(
            {
                "verdict": payload["verdict"],
                "selected_direction": payload["selected_direction"],
                "promotion_eligible": payload["promotion_eligible"],
                "improvement_vs_baseline": payload["improvement_vs_baseline"],
                "report": str(ROOT / "results" / "extension_research" / "extension_report.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
