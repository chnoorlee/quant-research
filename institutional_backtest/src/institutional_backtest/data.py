from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf


@dataclass(frozen=True)
class MarketData:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    benchmark_close: pd.Series
    manifest: dict[str, Any]

    @property
    def symbols(self) -> list[str]:
        return list(self.close.columns)


def _config_fingerprint(config: dict[str, Any]) -> str:
    payload = {
        "provider": config["data"]["provider"],
        "start": config["data"]["start"],
        "end_exclusive": config["data"]["end_exclusive"],
        "benchmark": config["data"]["benchmark"],
        "universe": config["data"]["universe"],
    }
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _field(raw: pd.DataFrame, name: str, tickers: list[str]) -> pd.DataFrame:
    if not isinstance(raw.columns, pd.MultiIndex):
        if len(tickers) != 1:
            raise ValueError("yfinance returned single-level columns for multiple tickers")
        frame = raw[[name]].rename(columns={name: tickers[0]})
    elif name in raw.columns.get_level_values(0):
        frame = raw[name].copy()
    elif name in raw.columns.get_level_values(1):
        frame = raw.xs(name, axis=1, level=1).copy()
    else:
        raise KeyError(f"missing yfinance field: {name}")
    frame.index = pd.DatetimeIndex(frame.index).tz_localize(None)
    return frame.reindex(columns=tickers).sort_index().astype(float)


def _write_cache(cache_dir: Path, frames: dict[str, pd.DataFrame], manifest: dict[str, Any]) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.to_parquet(cache_dir / f"{name}.parquet")
    manifest["cache_files"] = {
        f"{name}.parquet": {
            "sha256": hashlib.sha256((cache_dir / f"{name}.parquet").read_bytes()).hexdigest(),
            "bytes": (cache_dir / f"{name}.parquet").stat().st_size,
        }
        for name in frames
    }
    with (cache_dir / "manifest.json").open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)


def _load_cache(cache_dir: Path, fingerprint: str) -> tuple[dict[str, pd.DataFrame], dict[str, Any]] | None:
    manifest_path = cache_dir / "manifest.json"
    names = ("open", "high", "low", "close", "volume", "benchmark")
    if not manifest_path.exists() or any(not (cache_dir / f"{name}.parquet").exists() for name in names):
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("config_fingerprint") != fingerprint:
        return None
    expected_files = manifest.get("cache_files", {})
    if set(expected_files) != {f"{name}.parquet" for name in names}:
        return None
    for filename, expected in expected_files.items():
        path = cache_dir / filename
        if path.stat().st_size != int(expected["bytes"]):
            return None
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected["sha256"]:
            return None
    frames = {name: pd.read_parquet(cache_dir / f"{name}.parquet") for name in names}
    return frames, manifest


def validate_normalized_data(
    frames: dict[str, pd.DataFrame], benchmark: pd.DataFrame
) -> None:
    """Reject malformed or internally inconsistent external market data."""
    required = {"open", "high", "low", "close", "volume"}
    if set(frames) != required:
        raise ValueError(f"normalized data fields must be {sorted(required)}")
    reference = frames["close"]
    if reference.empty or not reference.index.is_monotonic_increasing or not reference.index.is_unique:
        raise ValueError("market-data index must be non-empty, unique, and increasing")
    for name, frame in frames.items():
        if not frame.index.equals(reference.index) or not frame.columns.equals(reference.columns):
            raise ValueError(f"{name} is not aligned with close")
        if frame.isna().any().any() or not np.isfinite(frame.to_numpy(float)).all():
            raise ValueError(f"{name} contains missing or non-finite values")
    if (frames["open"] <= 0).any().any() or (frames["close"] <= 0).any().any():
        raise ValueError("open/close prices must be positive")
    if (frames["volume"] < 0).any().any():
        raise ValueError("volume must be non-negative")
    maximum = frames["open"].where(frames["open"] >= frames["close"], frames["close"])
    minimum = frames["open"].where(frames["open"] <= frames["close"], frames["close"])
    tolerance = reference.abs() * 1e-10 + 1e-12
    if ((frames["high"] + tolerance) < maximum).any().any():
        raise ValueError("high is below open/close")
    if ((frames["low"] - tolerance) > minimum).any().any():
        raise ValueError("low is above open/close")
    if benchmark.shape[1] != 1 or not benchmark.index.equals(reference.index):
        raise ValueError("benchmark is not one-column and date-aligned")
    if benchmark.isna().any().any() or (benchmark <= 0).any().any():
        raise ValueError("benchmark contains missing or non-positive prices")


def download_market_data(
    config: dict[str, Any], cache_dir: str | Path, refresh: bool = False
) -> MarketData:
    """Download and normalize adjusted OHLCV from yfinance, or reuse an exact cache."""
    data_cfg = config["data"]
    cache_path = Path(cache_dir)
    fingerprint = _config_fingerprint(config)
    cached = None if refresh else _load_cache(cache_path, fingerprint)
    if cached is not None:
        frames, manifest = cached
        strategy_frames = {name: frames[name] for name in ("open", "high", "low", "close", "volume")}
        validate_normalized_data(strategy_frames, frames["benchmark"])
        benchmark = frames["benchmark"].iloc[:, 0].rename(data_cfg["benchmark"])
        return MarketData(
            frames["open"], frames["high"], frames["low"], frames["close"],
            frames["volume"], benchmark, manifest
        )

    strategy_symbols = list(data_cfg["universe"])
    benchmark_symbol = data_cfg["benchmark"]
    requested = list(dict.fromkeys(strategy_symbols + [benchmark_symbol]))
    raw = yf.download(
        tickers=requested,
        start=data_cfg["start"],
        end=data_cfg["end_exclusive"],
        auto_adjust=False,
        actions=False,
        repair=True,
        keepna=True,
        group_by="column",
        threads=True,
        progress=False,
        timeout=45,
    )
    if raw.empty:
        raise RuntimeError("yfinance returned no data")

    raw_open = _field(raw, "Open", requested)
    raw_high = _field(raw, "High", requested)
    raw_low = _field(raw, "Low", requested)
    raw_close = _field(raw, "Close", requested)
    adjusted_close = _field(raw, "Adj Close", requested)
    volume = _field(raw, "Volume", requested)
    adjustment = adjusted_close.div(raw_close.replace(0.0, np.nan))
    adjusted = {
        "open": raw_open * adjustment,
        "high": raw_high * adjustment,
        "low": raw_low * adjustment,
        "close": adjusted_close,
        "volume": volume,
    }

    min_bars = int(data_cfg["min_history_bars"])
    available = [symbol for symbol in strategy_symbols if adjusted_close[symbol].count() >= min_bars]
    dropped = sorted(set(strategy_symbols) - set(available))
    if len(available) < int(data_cfg["min_assets"]):
        raise RuntimeError(
            f"only {len(available)} assets have >= {min_bars} bars; "
            f"minimum is {data_cfg['min_assets']}"
        )

    first_dates = [adjusted_close[symbol].first_valid_index() for symbol in available]
    common_start = max(date for date in first_dates if date is not None)
    complete = pd.Series(True, index=adjusted_close.loc[common_start:].index)
    for frame in adjusted.values():
        complete &= frame.loc[common_start:, available].notna().all(axis=1)
    valid_dates = complete[complete].index
    if len(valid_dates) < min_bars:
        raise RuntimeError("complete-case aligned history is shorter than min_history_bars")

    frames = {name: frame.loc[valid_dates, available].copy() for name, frame in adjusted.items()}
    benchmark = adjusted_close.loc[valid_dates, [benchmark_symbol]].copy()
    validate_normalized_data(frames, benchmark)
    manifest = {
        "provider": "yfinance",
        "yfinance_version": yf.__version__,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_start": data_cfg["start"],
        "requested_end_exclusive": data_cfg["end_exclusive"],
        "actual_start": str(valid_dates.min().date()),
        "actual_end": str(valid_dates.max().date()),
        "requested_symbols": strategy_symbols,
        "included_symbols": available,
        "dropped_symbols": dropped,
        "benchmark": benchmark_symbol,
        "bars": int(len(valid_dates)),
        "config_fingerprint": fingerprint,
        "adjustment": "Adj Close and same-day Adj Close/Close factor applied to OHLC",
        "known_limitations": [
            "current frozen universe creates survivorship and selection bias",
            "Yahoo data is not a point-in-time vendor snapshot and may be backfilled",
            "delisting returns, borrow availability, and historical borrow fees are absent",
        ],
    }
    cache_frames = dict(frames)
    cache_frames["benchmark"] = benchmark
    _write_cache(cache_path, cache_frames, manifest)
    return MarketData(
        frames["open"], frames["high"], frames["low"], frames["close"],
        frames["volume"], benchmark.iloc[:, 0].rename(benchmark_symbol), manifest
    )
