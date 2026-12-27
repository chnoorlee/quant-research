from __future__ import annotations

import io
import json
import zipfile

import pandas as pd
import pytest

from institutional_backtest import positioning_data


def _config() -> dict:
    return {
        "external_signals": {
            "provider": "CFTC Traders in Financial Futures Futures Only",
            "archive_url_template": (
                "https://www.cftc.gov/files/dea/history/fut_fin_txt_{year}.zip"
            ),
            "years": [2025],
            "maximum_archive_bytes": 1_000_000,
            "maximum_uncompressed_member_bytes": 2_000_000,
            "required_columns": [
                "Market_and_Exchange_Names",
                "CFTC_Contract_Market_Code",
                "Open_Interest_All",
                "Dealer_Positions_Long_All",
                "Dealer_Positions_Short_All",
                "Asset_Mgr_Positions_Long_All",
                "Asset_Mgr_Positions_Short_All",
                "Lev_Money_Positions_Long_All",
                "Lev_Money_Positions_Short_All",
            ],
            "report_date_column_aliases": [
                "Report_Date_as_YYYY-MM-DD",
                "Report_Date_as_MM_DD_YYYY",
            ],
            "contracts": {
                "equity": {
                    "cftc_contract_market_code": "13874A",
                    "expected_name_regex": "^E-MINI S&P 500 - CME$",
                },
                "treasury_10y": {
                    "cftc_contract_market_code": "043602",
                    "expected_name_regex": "^UST 10Y NOTE - CBOT$",
                },
            },
            "normalization": "net_positions_divided_by_open_interest",
            "maximum_asof_gap_calendar_days": 21,
        }
    }


def _archive(date_column: str = "Report_Date_as_YYYY-MM-DD") -> bytes:
    rows = []
    for date in ["2025-01-07", "2025-01-14"]:
        for name, code in [
            ("E-MINI S&P 500 - CME", "13874A"),
            ("UST 10Y NOTE - CBOT", "043602"),
        ]:
            rows.append(
                {
                    "Market_and_Exchange_Names": name,
                    date_column: date,
                    "CFTC_Contract_Market_Code": code,
                    "Open_Interest_All": 1000,
                    "Dealer_Positions_Long_All": 100,
                    "Dealer_Positions_Short_All": 200,
                    "Asset_Mgr_Positions_Long_All": 300,
                    "Asset_Mgr_Positions_Short_All": 100,
                    "Lev_Money_Positions_Long_All": 200,
                    "Lev_Money_Positions_Short_All": 250,
                }
            )
    table = pd.DataFrame(rows).to_csv(index=False).encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("FinFutYY.txt", table)
    return buffer.getvalue()


def test_cftc_archive_parses_contracts_and_net_shares(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(positioning_data, "_fetch_archive", lambda *_: _archive())
    result = positioning_data.download_positioning_data(
        _config(), tmp_path, refresh=True
    )
    assert list(result.net_shares.index.strftime("%Y-%m-%d")) == [
        "2025-01-07",
        "2025-01-14",
    ]
    assert result.net_shares["equity_asset_manager_net_share"].tolist() == [
        0.2,
        0.2,
    ]
    assert result.net_shares["treasury_10y_dealer_net_share"].tolist() == [
        -0.1,
        -0.1,
    ]


def test_cftc_cache_hash_detects_tampering(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(positioning_data, "_fetch_archive", lambda *_: _archive())
    positioning_data.download_positioning_data(_config(), tmp_path, refresh=True)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["common_observations"] == 2
    (tmp_path / "fut_fin_txt_2025.zip").write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="integrity"):
        positioning_data.download_positioning_data(_config(), tmp_path)


def test_cftc_legacy_report_date_alias_is_supported(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        positioning_data,
        "_fetch_archive",
        lambda *_: _archive("Report_Date_as_MM_DD_YYYY"),
    )
    result = positioning_data.download_positioning_data(
        _config(), tmp_path, refresh=True
    )
    assert result.manifest["first_report_date"] == "2025-01-07"


def test_cftc_archive_url_and_member_are_restricted(tmp_path) -> None:
    config = _config()
    config["external_signals"]["archive_url_template"] = (
        "https://example.com/fut_fin_txt_{year}.zip"
    )
    with pytest.raises(ValueError, match="unapproved"):
        positioning_data.download_positioning_data(config, tmp_path, refresh=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../FinFutYY.txt", b"unsafe")
    with pytest.raises(ValueError, match="unsafe"):
        positioning_data._extract_single_table(buffer.getvalue(), 1000)
