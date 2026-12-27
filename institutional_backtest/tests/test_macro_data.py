from __future__ import annotations

import json

import pytest

from institutional_backtest import macro_data


def _config() -> dict:
    return {
        "external_signals": {
            "provider": "Federal Reserve Bank of St. Louis FRED",
            "series": {
                "T10Y2Y": {
                    "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y"
                },
                "CREDIT_SPREAD": {
                    "source_id": "BAA10Y",
                    "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAA10Y",
                },
            },
            "required_date_column": "observation_date",
            "maximum_forward_fill_sessions": 0,
            "conservative_publication_lag_market_sessions": 2,
        }
    }


def test_parse_fred_csv_normalizes_missing_and_sorts() -> None:
    payload = b"observation_date,T10Y2Y\n2024-01-03,.\n2024-01-02,0.25\n"
    result = macro_data._parse_fred_csv(payload, "T10Y2Y", "T10Y2Y", "observation_date")
    assert list(result.index.strftime("%Y-%m-%d")) == ["2024-01-02"]
    assert result.tolist() == [0.25]


def test_fred_cache_is_hashed_and_tampering_fails(tmp_path, monkeypatch) -> None:
    payloads = {
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y": b"observation_date,T10Y2Y\n2024-01-02,0.25\n",
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAA10Y": b"observation_date,BAA10Y\n2024-01-02,3.5\n",
    }
    monkeypatch.setattr(macro_data, "_fetch_bytes", payloads.__getitem__)
    result = macro_data.download_macro_signals(_config(), tmp_path, refresh=True)
    assert result.values.columns.tolist() == ["T10Y2Y", "CREDIT_SPREAD"]
    assert json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))[
        "series"
    ]["CREDIT_SPREAD"]["source_id"] == "BAA10Y"
    (tmp_path / "T10Y2Y.csv").write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="integrity"):
        macro_data.download_macro_signals(_config(), tmp_path)


def test_fred_source_host_and_query_are_enforced(tmp_path) -> None:
    config = _config()
    config["external_signals"]["series"]["T10Y2Y"]["url"] = (
        "https://example.com/graph.csv?id=T10Y2Y"
    )
    with pytest.raises(ValueError, match="unapproved"):
        macro_data.download_macro_signals(config, tmp_path, refresh=True)
