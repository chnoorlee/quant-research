from __future__ import annotations

import json

import pandas as pd

from institutional_backtest.data import _load_cache, _write_cache


def test_cache_hash_detects_tampering(tmp_path) -> None:
    index = pd.bdate_range("2024-01-01", periods=3)
    frame = pd.DataFrame({"A": [1.0, 2.0, 3.0]}, index=index)
    frames = {
        "open": frame,
        "high": frame,
        "low": frame,
        "close": frame,
        "volume": frame,
        "benchmark": frame,
    }
    manifest = {"config_fingerprint": "abc"}
    _write_cache(tmp_path, frames, manifest)
    assert _load_cache(tmp_path, "abc") is not None
    path = tmp_path / "close.parquet"
    raw = bytearray(path.read_bytes())
    raw[len(raw) // 2] ^= 1
    path.write_bytes(raw)
    assert _load_cache(tmp_path, "abc") is None
    written = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert "close.parquet" in written["cache_files"]
