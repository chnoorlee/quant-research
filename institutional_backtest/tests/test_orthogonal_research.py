from __future__ import annotations

import pandas as pd

from institutional_backtest.orthogonal_research import (
    _effective_development_start,
    _passes_development,
    _select_by_development_only,
)


def test_selection_ignores_holdout_columns() -> None:
    scorecard = pd.DataFrame(
        {
            "development_pass": [True, True],
            "development_sharpe_25bps": [0.8, 0.6],
            "development_annual_turnover": [12.0, 8.0],
            "validation_sharpe_10bps": [-5.0, 5.0],
            "confirmation_sharpe_10bps": [-5.0, 5.0],
        },
        index=["dev_winner", "holdout_winner"],
    )
    assert _select_by_development_only(scorecard) == "dev_winner"
    scorecard.loc[:, ["validation_sharpe_10bps", "confirmation_sharpe_10bps"]] *= -1
    assert _select_by_development_only(scorecard) == "dev_winner"


def test_effective_start_uses_latest_candidate_warmup() -> None:
    declared = pd.Timestamp("2015-01-05")
    active = [pd.Timestamp("2014-12-01"), pd.Timestamp("2015-01-09")]
    assert _effective_development_start(declared, active) == pd.Timestamp("2015-01-09")


def test_orthogonal_global_multiplicity_is_a_hard_gate() -> None:
    row = pd.Series(
        {
            "development_sharpe_25bps": 0.8,
            "development_max_drawdown_10bps": -0.10,
            "development_annual_turnover": 10.0,
            "development_incumbent_return_correlation": 0.2,
            "development_bh_q_value": 0.04,
            "development_global_bonferroni_p": 0.20,
        }
    )
    gates = {
        "min_sharpe_25bps": 0.3,
        "max_drawdown_pct_10bps": 25.0,
        "max_annual_turnover": 20.0,
        "max_abs_incumbent_return_correlation": 0.7,
        "max_bh_fdr_q_value": 0.1,
        "max_global_bonferroni_p": 0.1,
    }
    assert not _passes_development(row, gates)
