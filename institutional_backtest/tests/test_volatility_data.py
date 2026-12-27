from __future__ import annotations

import json

import pytest

from institutional_backtest import volatility_data


def _config() -> dict:
    return {
        "external_signals": {
            "provider": "Cboe Global Indices",
            "series": {
                "VIX": {"url": "https://cdn.cboe.com/VIX.csv"},
                "VIX3M": {"url": "https://cdn.cboe.com/VIX3M.csv"},
            },
            "required_columns": ["DATE", "CLOSE"],
            "signal_observation": "official_daily_close",
            "maximum_forward_fill_sessions": 0,
        }
    }


def test_parse_cboe_csv_normalizes_and_sorts() -> None:
    payload = b"DATE,OPEN,CLOSE\n01/03/2024,15,16\n01/02/2024,14,15\n"
    result = volatility_data._parse_cboe_csv(payload, "VIX", ["DATE", "CLOSE"])
    assert list(result.index.strftime("%Y-%m-%d")) == ["2024-01-02", "2024-01-03"]
    assert result.tolist() == [15.0, 16.0]


def test_parse_cboe_csv_supports_series_named_value_column() -> None:
    payload = b"DATE,SKEW\n01/03/2024,125\n01/02/2024,120\n"
    result = volatility_data._parse_cboe_csv(
        payload, "SKEW", ["DATE"], value_column="SKEW"
    )
    assert result.tolist() == [120.0, 125.0]


def test_cboe_cache_is_hashed_and_tampering_fails(tmp_path, monkeypatch) -> None:
    payloads = {
        "https://cdn.cboe.com/VIX.csv": b"DATE,CLOSE\n01/02/2024,15\n01/03/2024,16\n",
        "https://cdn.cboe.com/VIX3M.csv": b"DATE,CLOSE\n01/02/2024,17\n01/03/2024,18\n",
    }
    monkeypatch.setattr(volatility_data, "_fetch_bytes", payloads.__getitem__)
    result = volatility_data.download_volatility_signals(_config(), tmp_path, refresh=True)
    assert result.close.columns.tolist() == ["VIX", "VIX3M"]
    assert json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))[
        "common_observations"
    ] == 2
    (tmp_path / "VIX.csv").write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="integrity"):
        volatility_data.download_volatility_signals(_config(), tmp_path, refresh=False)


def test_cboe_source_host_is_allowlisted(tmp_path) -> None:
    config = _config()
    config["external_signals"]["series"]["VIX"]["url"] = "https://example.com/VIX.csv"
    with pytest.raises(ValueError, match="unapproved"):
        volatility_data.download_volatility_signals(config, tmp_path, refresh=True)
