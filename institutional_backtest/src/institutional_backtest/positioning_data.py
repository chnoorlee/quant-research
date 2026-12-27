from __future__ import annotations

import hashlib
import io
import json
import re
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PositioningData:
    net_shares: pd.DataFrame
    manifest: dict[str, Any]


_CATEGORY_COLUMNS = {
    "dealer": ("Dealer_Positions_Long_All", "Dealer_Positions_Short_All"),
    "asset_manager": (
        "Asset_Mgr_Positions_Long_All",
        "Asset_Mgr_Positions_Short_All",
    ),
    "leveraged_money": (
        "Lev_Money_Positions_Long_All",
        "Lev_Money_Positions_Short_All",
    ),
}


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _positioning_fingerprint(config: dict[str, Any]) -> str:
    external = config["external_signals"]
    payload = {
        "provider": external["provider"],
        "archive_url_template": external["archive_url_template"],
        "years": external["years"],
        "required_columns": external["required_columns"],
        "report_date_column_aliases": external["report_date_column_aliases"],
        "contracts": external["contracts"],
        "normalization": external["normalization"],
        "maximum_asof_gap_calendar_days": external[
            "maximum_asof_gap_calendar_days"
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return _sha256_bytes(encoded)


def _validate_archive_url(url: str, year: int) -> None:
    parsed = urlparse(url)
    expected_path = f"/files/dea/history/fut_fin_txt_{year}.zip"
    if (
        parsed.scheme != "https"
        or parsed.hostname != "www.cftc.gov"
        or parsed.port is not None
        or parsed.path != expected_path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"unapproved CFTC archive URL: {url}")


def _fetch_archive(url: str, maximum_bytes: int) -> bytes:
    request = Request(url, headers={"User-Agent": "institutional-alpha-research/1.0"})
    last_error: OSError | None = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                payload = response.read(maximum_bytes + 1)
            break
        except OSError as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2**attempt)
    else:
        raise RuntimeError(f"CFTC archive download failed after retries: {url}") from last_error
    if not payload or len(payload) > maximum_bytes:
        raise ValueError(f"CFTC archive has invalid size: {len(payload)}")
    return payload


def _extract_single_table(payload: bytes, maximum_member_bytes: int) -> bytes:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise ValueError("CFTC payload is not a valid ZIP archive") from exc
    with archive:
        members = [entry for entry in archive.infolist() if not entry.is_dir()]
        if len(members) != 1:
            raise ValueError("CFTC archive must contain exactly one data member")
        member = members[0]
        pure_name = PurePosixPath(member.filename.replace("\\", "/"))
        if (
            pure_name.name != str(pure_name)
            or pure_name.suffix.lower() not in {".txt", ".csv"}
            or member.file_size <= 0
            or member.file_size > maximum_member_bytes
        ):
            raise ValueError(f"unsafe CFTC archive member: {member.filename}")
        with archive.open(member) as stream:
            table = stream.read(maximum_member_bytes + 1)
    if not table or len(table) > maximum_member_bytes:
        raise ValueError("CFTC uncompressed table exceeds configured size")
    return table


def _parse_year_table(
    table: bytes,
    year: int,
    required_columns: list[str],
    report_date_aliases: list[str],
    contracts: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    frame = pd.read_csv(io.BytesIO(table), dtype=str)
    frame.columns = [str(column).strip() for column in frame.columns]
    missing = sorted(set(required_columns) - set(frame.columns))
    if missing:
        raise ValueError(f"CFTC {year} table missing columns: {missing}")
    available_date_columns = [
        column for column in report_date_aliases if column in frame.columns
    ]
    if len(available_date_columns) != 1:
        raise ValueError(
            f"CFTC {year} table must contain exactly one report-date alias: "
            f"{available_date_columns}"
        )
    report_date_column = available_date_columns[0]
    selected_columns = required_columns + [report_date_column]
    selected_frames: list[pd.DataFrame] = []
    contract_manifest: dict[str, Any] = {}
    for contract_name, definition in contracts.items():
        code = str(definition["cftc_contract_market_code"])
        selected = frame.loc[
            frame["CFTC_Contract_Market_Code"].str.strip().eq(code),
            selected_columns,
        ].copy()
        if selected.empty:
            raise ValueError(f"CFTC {year} table has no rows for contract {code}")
        names = sorted(selected["Market_and_Exchange_Names"].str.strip().unique())
        pattern = re.compile(str(definition["expected_name_regex"]))
        if not names or any(pattern.fullmatch(name) is None for name in names):
            raise ValueError(
                f"CFTC {year} contract {code} label mismatch: {names}"
            )
        dates = pd.to_datetime(
            selected[report_date_column], format="%Y-%m-%d", errors="coerce"
        )
        if dates.isna().any():
            raise ValueError(f"CFTC {year} contract {code} has invalid report dates")
        numeric_columns = ["Open_Interest_All"] + [
            column
            for pair in _CATEGORY_COLUMNS.values()
            for column in pair
        ]
        numeric = selected[numeric_columns].apply(pd.to_numeric, errors="coerce")
        if numeric.isna().any().any() or (numeric < 0.0).any().any():
            raise ValueError(f"CFTC {year} contract {code} has invalid positions")
        if (numeric["Open_Interest_All"] <= 0.0).any():
            raise ValueError(f"CFTC {year} contract {code} has invalid open interest")
        normalized = pd.DataFrame(index=dates)
        for category, (long_column, short_column) in _CATEGORY_COLUMNS.items():
            normalized[f"{contract_name}_{category}_net_share"] = (
                numeric[long_column].to_numpy() - numeric[short_column].to_numpy()
            ) / numeric["Open_Interest_All"].to_numpy()
        normalized.index.name = "report_date"
        if normalized.index.has_duplicates:
            raise ValueError(f"CFTC {year} contract {code} has duplicate report dates")
        selected_frames.append(normalized.sort_index())
        contract_manifest[contract_name] = {
            "cftc_contract_market_code": code,
            "labels": names,
            "observations": int(len(normalized)),
            "first_date": str(normalized.index.min().date()),
            "last_date": str(normalized.index.max().date()),
        }
    combined = pd.concat(selected_frames, axis=1, join="inner").sort_index()
    if combined.empty or combined.isna().any().any():
        raise ValueError(f"CFTC {year} contracts have no complete common observations")
    return combined, contract_manifest


def _validate_normalized(
    frame: pd.DataFrame, expected_columns: list[str], maximum_gap_days: int
) -> None:
    if list(frame.columns) != expected_columns:
        raise ValueError("normalized CFTC positioning columns do not match contract order")
    if frame.empty or not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
        raise ValueError("normalized CFTC positioning index is invalid")
    if frame.isna().any().any() or not np.isfinite(frame.to_numpy(dtype=float)).all():
        raise ValueError("normalized CFTC positioning contains non-finite values")
    if (frame.abs() > 1.0).any().any():
        raise ValueError("normalized CFTC net position exceeds open interest")
    gaps = frame.index.to_series().diff().dt.days.dropna()
    if not gaps.empty and int(gaps.max()) > maximum_gap_days:
        raise ValueError(
            f"CFTC report-date gap exceeds {maximum_gap_days} calendar days"
        )


def _verify_cache_file(cache: Path, name: str, entry: dict[str, Any]) -> None:
    path = cache / name
    if not path.is_file():
        raise FileNotFoundError(f"CFTC cache file missing: {name}")
    if path.stat().st_size != int(entry["bytes"]) or _sha256_file(path) != entry["sha256"]:
        raise RuntimeError(f"CFTC cache integrity failure: {name}")


def download_positioning_data(
    config: dict[str, Any], cache: str | Path, refresh: bool = False
) -> PositioningData:
    cache_path = Path(cache)
    manifest_path = cache_path / "manifest.json"
    normalized_name = "net_position_shares.parquet"
    external = config["external_signals"]
    fingerprint = _positioning_fingerprint(config)
    contracts = external["contracts"]
    expected_columns = [
        f"{contract}_{category}_net_share"
        for contract in contracts
        for category in _CATEGORY_COLUMNS
    ]
    maximum_gap_days = int(external["maximum_asof_gap_calendar_days"])

    if manifest_path.exists() and not refresh:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["config_fingerprint"] != fingerprint:
            raise RuntimeError("CFTC cache fingerprint does not match config")
        for name, entry in manifest["cache_files"].items():
            _verify_cache_file(cache_path, name, entry)
        frame = pd.read_parquet(cache_path / normalized_name)
        _validate_normalized(frame, expected_columns, maximum_gap_days)
        return PositioningData(frame, manifest)

    cache_path.mkdir(parents=True, exist_ok=True)
    required = [str(column) for column in external["required_columns"]]
    report_date_aliases = [
        str(column) for column in external["report_date_column_aliases"]
    ]
    maximum_archive_bytes = int(external["maximum_archive_bytes"])
    maximum_member_bytes = int(external["maximum_uncompressed_member_bytes"])
    yearly_frames: list[pd.DataFrame] = []
    yearly_manifest: dict[str, Any] = {}
    cache_files: dict[str, Any] = {}
    for raw_year in external["years"]:
        year = int(raw_year)
        url = str(external["archive_url_template"]).format(year=year)
        _validate_archive_url(url, year)
        payload = _fetch_archive(url, maximum_archive_bytes)
        table = _extract_single_table(payload, maximum_member_bytes)
        normalized, contract_manifest = _parse_year_table(
            table, year, required, report_date_aliases, contracts
        )
        yearly_frames.append(normalized)
        raw_name = f"fut_fin_txt_{year}.zip"
        raw_path = cache_path / raw_name
        raw_path.write_bytes(payload)
        cache_files[raw_name] = {
            "sha256": _sha256_bytes(payload),
            "bytes": len(payload),
        }
        yearly_manifest[str(year)] = {
            "url": url,
            "archive_bytes": len(payload),
            "table_bytes": len(table),
            "contracts": contract_manifest,
        }
    frame = pd.concat(yearly_frames).sort_index()
    _validate_normalized(frame, expected_columns, maximum_gap_days)
    normalized_path = cache_path / normalized_name
    frame.to_parquet(normalized_path)
    cache_files[normalized_name] = {
        "sha256": _sha256_file(normalized_path),
        "bytes": normalized_path.stat().st_size,
    }
    manifest = {
        "provider": external["provider"],
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "config_fingerprint": fingerprint,
        "normalization": external["normalization"],
        "first_report_date": str(frame.index.min().date()),
        "last_report_date": str(frame.index.max().date()),
        "common_observations": int(len(frame)),
        "years": yearly_manifest,
        "cache_files": cache_files,
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return PositioningData(frame, manifest)
