from __future__ import annotations

import json

import pandas as pd
import pytest

from institutional_backtest.tactical_research_common import (
    passes_development,
    passes_holdout,
    select_by_development_only,
    verify_prior_trial_count,
)


def test_sector_selection_cannot_see_holdout_results() -> None:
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


def test_sector_global_multiplicity_is_a_hard_gate() -> None:
    row = pd.Series(
        {
            "development_sharpe_25bps": 0.8,
            "development_capm_annual_alpha_25bps": 0.02,
            "development_capm_alpha_bh_q": 0.04,
            "development_capm_alpha_global_bonferroni_p": 0.20,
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
        "max_annual_turnover": 8.0,
    }
    assert not passes_development(row, gates)


def test_sector_holdout_requires_positive_after_cost_alpha() -> None:
    row = pd.Series(
        {
            "validation_sharpe_10bps": 0.8,
            "validation_cagr_10bps": 0.06,
            "validation_capm_annual_alpha_10bps": -0.001,
            "validation_max_drawdown_10bps": -0.10,
        }
    )
    gates = {
        "min_sharpe_10bps": 0.5,
        "min_cagr_10bps": 0.03,
        "min_annual_capm_alpha": 0.0,
        "max_drawdown_pct_10bps": 25.0,
    }
    assert not passes_holdout(row, "validation", gates, require_positive_alpha=True)


def test_sector_prior_trial_count_must_match_ledger(tmp_path) -> None:
    (tmp_path / "research_ledger.json").write_text(
        json.dumps(
            {
                "global_nonbaseline_trial_count": 22,
                "batches": [
                    {"name": "prior", "candidate_trials": 17},
                    {"name": "sector_rotation_breadth_v1", "candidate_trials": 5},
                    {"name": "later_batch", "candidate_trials": 5},
                ],
            }
        ),
        encoding="utf-8",
    )
    verify_prior_trial_count(tmp_path, 17, "sector_rotation_breadth_v1")
    with pytest.raises(ValueError, match="mismatch"):
        verify_prior_trial_count(tmp_path, 16, "sector_rotation_breadth_v1")
