from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import pandas as pd


@dataclass(frozen=True)
class VolatilitySignalData:
    close: pd.DataFrame
    manifest: dict[str, Any]


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _signal_fingerprint(config: dict[str, Any]) -> str:
    external = config["external_signals"]
    payload = {
        "provider": external["provider"],
        "series": external["series"],
        "required_columns": external["required_columns"],
        "signal_observation": external["signal_observation"],
        "maximum_forward_fill_sessions": external["maximum_forward_fill_sessions"],
    }
    if "value_columns" in external:
        payload["value_columns"] = external["value_columns"]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(encoded)


def _validate_source(series_id: str, url: str) -> None:
    if not re.fullmatch(r"[A-Z0-9_]+", series_id):
        raise ValueError(f"unsafe Cboe series id: {series_id}")
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "cdn.cboe.com":
        raise ValueError(f"unapproved Cboe signal URL: {url}")


def _fetch_bytes(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "institutional-alpha-research/1.0"})
    with urlopen(request, timeout=30) as response:
        payload = response.read(20_000_001)
    if not payload or len(payload) > 20_000_000:
        raise ValueError(f"Cboe response has invalid size: {len(payload)}")
    return payload


def _parse_cboe_csv(
    payload: bytes,
    series_id: str,
    required: list[str],
    value_column: str = "CLOSE",
) -> pd.Series:
    frame = pd.read_csv(io.BytesIO(payload))
    frame.columns = [str(column).strip().upper() for column in frame.columns]
    normalized_value_column = value_column.strip().upper()
    missing = sorted((set(required) | {normalized_value_column}) - set(frame.columns))
    if missing:
        raise ValueError(f"{series_id} Cboe CSV missing columns: {missing}")
    dates = pd.to_datetime(frame["DATE"], errors="coerce")
    values = pd.to_numeric(frame[normalized_value_column], errors="coerce")
    normalized = pd.DataFrame({"date": dates, series_id: values}).dropna()
    if normalized.empty:
        raise ValueError(f"{series_id} Cboe CSV has no valid observations")
    if normalized["date"].duplicated().any():
        raise ValueError(f"{series_id} Cboe CSV contains duplicate dates")
    normalized = normalized.set_index("date").sort_index()[series_id].astype(float)
    if not normalized.index.is_monotonic_increasing or (normalized <= 0.0).any():
        raise ValueError(f"{series_id} Cboe CSV contains invalid close values")
    return normalized.rename(series_id)


def _validate_normalized(frame: pd.DataFrame, expected_columns: list[str]) -> None:
    if list(frame.columns) != expected_columns:
        raise ValueError("normalized Cboe signal columns do not match config order")
    if frame.empty or not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
        raise ValueError("normalized Cboe signal index is invalid")
    if frame.isna().any().any() or (frame <= 0.0).any().any():
        raise ValueError("normalized Cboe signals contain missing or non-positive values")


def _verify_cache_file(cache: Path, name: str, entry: dict[str, Any]) -> None:
    path = cache / name
    if not path.is_file():
        raise FileNotFoundError(f"Cboe cache file missing: {name}")
    if path.stat().st_size != int(entry["bytes"]) or _sha256_file(path) != entry["sha256"]:
        raise RuntimeError(f"Cboe cache integrity failure: {name}")


def download_volatility_signals(
    config: dict[str, Any], cache: str | Path, refresh: bool = False
) -> VolatilitySignalData:
    cache_path = Path(cache)
    manifest_path = cache_path / "manifest.json"
    fingerprint = _signal_fingerprint(config)
    external = config["external_signals"]
    series_config = external["series"]
    series_ids = list(series_config)
    required = [str(value).upper() for value in external["required_columns"]]
    value_columns = {
        str(series): str(column).upper()
        for series, column in external.get("value_columns", {}).items()
    }
    normalized_name = "signals.parquet"

    if manifest_path.exists() and not refresh:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["config_fingerprint"] != fingerprint:
            raise RuntimeError("Cboe signal cache fingerprint does not match config")
        for name, entry in manifest["cache_files"].items():
            _verify_cache_file(cache_path, name, entry)
        frame = pd.read_parquet(cache_path / normalized_name)
        _validate_normalized(frame, series_ids)
        return VolatilitySignalData(frame, manifest)

    cache_path.mkdir(parents=True, exist_ok=True)
    normalized: list[pd.Series] = []
    series_manifest: dict[str, Any] = {}
    cache_files: dict[str, Any] = {}
    for series_id, definition in series_config.items():
        url = str(definition["url"])
        _validate_source(series_id, url)
        payload = _fetch_bytes(url)
        raw_name = f"{series_id}.csv"
        raw_path = cache_path / raw_name
        raw_path.write_bytes(payload)
        value_column = value_columns.get(series_id, "CLOSE")
        parsed = _parse_cboe_csv(payload, series_id, required, value_column)
        normalized.append(parsed)
        cache_files[raw_name] = {"sha256": _sha256_bytes(payload), "bytes": len(payload)}
        series_manifest[series_id] = {
            "url": url,
            "first_date": str(parsed.index.min().date()),
            "last_date": str(parsed.index.max().date()),
            "observations": int(len(parsed)),
            "value_column": value_column,
        }
    frame = pd.concat(normalized, axis=1, join="inner").dropna()
    _validate_normalized(frame, series_ids)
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
        "signal_observation": external["signal_observation"],
        "maximum_forward_fill_sessions": int(external["maximum_forward_fill_sessions"]),
        "common_start": str(frame.index.min().date()),
        "common_end": str(frame.index.max().date()),
        "common_observations": int(len(frame)),
        "series": series_manifest,
        "cache_files": cache_files,
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return VolatilitySignalData(frame, manifest)
