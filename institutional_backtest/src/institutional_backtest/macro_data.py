from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MacroSignalData:
    values: pd.DataFrame
    manifest: dict[str, Any]


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _signal_fingerprint(config: dict[str, Any]) -> str:
    external = config["external_signals"]
    fields = (
        "provider",
        "series",
        "required_date_column",
        "maximum_forward_fill_sessions",
        "conservative_publication_lag_market_sessions",
    )
    payload = {field: external[field] for field in fields}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(encoded)


def _validate_source(series_id: str, source_id: str, url: str) -> None:
    for label, value in (("series", series_id), ("source", source_id)):
        if not re.fullmatch(r"[A-Z0-9_]+", value):
            raise ValueError(f"unsafe FRED {label} id: {value}")
    parsed = urlparse(url)
    query_id = parse_qs(parsed.query).get("id", [])
    if (
        parsed.scheme != "https"
        or parsed.hostname != "fred.stlouisfed.org"
        or parsed.path != "/graph/fredgraph.csv"
        or query_id != [source_id]
    ):
        raise ValueError(f"unapproved FRED signal URL: {url}")


def _fetch_bytes(url: str) -> bytes:
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl is not None:
        completed = subprocess.run(
            [
                curl,
                "--fail",
                "--silent",
                "--show-error",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--max-time",
                "120",
                "--max-filesize",
                "20000000",
                url,
            ],
            capture_output=True,
            check=False,
            timeout=130,
        )
        if completed.returncode == 0 and completed.stdout:
            payload = completed.stdout
            if len(payload) > 20_000_000:
                raise ValueError(f"FRED response has invalid size: {len(payload)}")
            return payload
    request = Request(url, headers={"User-Agent": "institutional-alpha-research/1.0"})
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                payload = response.read(20_000_001)
            break
        except (OSError, TimeoutError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(1.0 + attempt)
    else:
        raise RuntimeError(f"FRED download failed after three attempts: {url}") from last_error
    if not payload or len(payload) > 20_000_000:
        raise ValueError(f"FRED response has invalid size: {len(payload)}")
    return payload


def _parse_fred_csv(
    payload: bytes,
    series_id: str,
    source_id: str,
    date_column: str,
) -> pd.Series:
    frame = pd.read_csv(io.BytesIO(payload))
    normalized_columns = {str(column).strip().lower(): column for column in frame.columns}
    normalized_date = date_column.strip().lower()
    source_key = source_id.strip().lower()
    if normalized_date not in normalized_columns or source_key not in normalized_columns:
        raise ValueError(f"{series_id} FRED CSV schema does not match the frozen contract")
    dates = pd.to_datetime(frame[normalized_columns[normalized_date]], errors="coerce")
    values = pd.to_numeric(frame[normalized_columns[source_key]], errors="coerce")
    normalized = pd.DataFrame({"date": dates, series_id: values}).dropna()
    if normalized.empty:
        raise ValueError(f"{series_id} FRED CSV has no valid observations")
    if normalized["date"].duplicated().any():
        raise ValueError(f"{series_id} FRED CSV contains duplicate dates")
    result = normalized.set_index("date").sort_index()[series_id].astype(float)
    if not result.index.is_monotonic_increasing or not np.isfinite(result.to_numpy()).all():
        raise ValueError(f"{series_id} FRED CSV observations are invalid")
    return result.rename(series_id)


def _verify_cache_file(cache: Path, name: str, entry: dict[str, Any]) -> None:
    path = cache / name
    if not path.is_file():
        raise FileNotFoundError(f"FRED cache file missing: {name}")
    if path.stat().st_size != int(entry["bytes"]) or _sha256_file(path) != entry["sha256"]:
        raise RuntimeError(f"FRED cache integrity failure: {name}")


def _validate_normalized(frame: pd.DataFrame, expected: list[str]) -> None:
    if list(frame.columns) != expected:
        raise ValueError("normalized FRED signal columns do not match config order")
    if frame.empty or frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError("normalized FRED signal index is invalid")
    if frame.notna().sum().min() == 0:
        raise ValueError("a normalized FRED series has no observations")
    if not np.isfinite(frame.to_numpy(dtype=float, na_value=np.nan)[frame.notna()]).all():
        raise ValueError("normalized FRED signals contain non-finite observations")


def download_macro_signals(
    config: dict[str, Any], cache: str | Path, refresh: bool = False
) -> MacroSignalData:
    cache_path = Path(cache)
    manifest_path = cache_path / "manifest.json"
    external = config["external_signals"]
    fingerprint = _signal_fingerprint(config)
    series_config = external["series"]
    series_ids = list(series_config)
    normalized_name = "signals.parquet"

    if manifest_path.exists() and not refresh:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["config_fingerprint"] != fingerprint:
            raise RuntimeError("FRED signal cache fingerprint does not match config")
        for name, entry in manifest["cache_files"].items():
            _verify_cache_file(cache_path, name, entry)
        frame = pd.read_parquet(cache_path / normalized_name)
        _validate_normalized(frame, series_ids)
        return MacroSignalData(frame, manifest)

    cache_path.mkdir(parents=True, exist_ok=True)
    normalized: list[pd.Series] = []
    series_manifest: dict[str, Any] = {}
    cache_files: dict[str, Any] = {}
    for series_id, definition in series_config.items():
        source_id = str(definition.get("source_id", series_id))
        url = str(definition["url"])
        _validate_source(series_id, source_id, url)
        payload = _fetch_bytes(url)
        raw_name = f"{series_id}.csv"
        raw_path = cache_path / raw_name
        raw_path.write_bytes(payload)
        parsed = _parse_fred_csv(
            payload,
            series_id,
            source_id,
            str(external["required_date_column"]),
        )
        normalized.append(parsed)
        cache_files[raw_name] = {"sha256": _sha256_bytes(payload), "bytes": len(payload)}
        series_manifest[series_id] = {
            "source_id": source_id,
            "url": url,
            "first_date": str(parsed.index.min().date()),
            "last_date": str(parsed.index.max().date()),
            "observations": int(len(parsed)),
        }
    frame = pd.concat(normalized, axis=1, join="outer").sort_index()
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
        "maximum_forward_fill_sessions": int(external["maximum_forward_fill_sessions"]),
        "conservative_publication_lag_market_sessions": int(
            external["conservative_publication_lag_market_sessions"]
        ),
        "combined_start": str(frame.index.min().date()),
        "combined_end": str(frame.index.max().date()),
        "combined_rows": int(len(frame)),
        "series": series_manifest,
        "cache_files": cache_files,
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return MacroSignalData(frame, manifest)
