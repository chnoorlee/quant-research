from __future__ import annotations

import pandas as pd

from institutional_backtest.tactical_research_common import (
    passes_development,
    select_by_development_only,
)


def test_etf_selection_cannot_see_holdout_results() -> None:
    scorecard = pd.DataFrame(
        {
            "development_pass": [True, True],
            "development_sharpe_25bps": [0.9, 0.8],
            "development_annual_turnover": [2.0, 1.0],
            "validation_sharpe_10bps": [-2.0, 2.0],
            "confirmation_sharpe_10bps": [-2.0, 2.0],
        },
        index=["development_winner", "holdout_winner"],
    )
    assert select_by_development_only(scorecard) == "development_winner"
    scorecard.loc[:, ["validation_sharpe_10bps", "confirmation_sharpe_10bps"]] *= -1
    assert select_by_development_only(scorecard) == "development_winner"


def test_etf_global_multiplicity_is_a_hard_gate() -> None:
    row = pd.Series(
        {
            "development_sharpe_25bps": 0.8,
            "development_capm_annual_alpha_25bps": 0.02,
            "development_capm_alpha_bh_q": 0.04,
            "development_capm_alpha_global_bonferroni_p": 0.30,
            "development_max_drawdown_10bps": -0.10,
            "development_annual_turnover": 2.0,
        }
    )
    gates = {
        "min_sharpe_25bps": 0.65,
        "min_annual_capm_alpha": 0.0,
        "max_capm_alpha_bh_q_value": 0.1,
        "max_global_bonferroni_p": 0.1,
        "max_drawdown_pct_10bps": 25.0,
        "max_annual_turnover": 5.0,
    }
    assert not passes_development(row, gates)
