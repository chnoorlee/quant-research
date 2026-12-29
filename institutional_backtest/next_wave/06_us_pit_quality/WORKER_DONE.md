# 06_us_pit_quality

- Branch `audit/06_us_pit_quality`, preregistration `1541863a4db7d52ef96d44976a7a0fd20ae515b8`, audited implementation `7ef0fbf1cb84c8d11a6acbbec51604d3f1a36e5d`. This handoff is a separate commit.
- Relative directory `institutional_backtest/next_wave/06_us_pit_quality/`. Integrate tracked files only. Local ignored .venv is specific to this checkout.
- README.md, preregistration.json, candidate_ledger.json, manifest.json, evidence.json, audit.py, pit.py, test_pit.py.
- Offline CLI byte comparison and manifest artifact hashes passed. Seven unittest checks passed. No original engines rerun. No external writes or push.
- Complete for audit. No new alpha trials. Zero capital. Missing original prices, event vintages, historical constituents, delistings, execution evidence and independent replay block promotion. See README.md for AMD zero volume, sector prefix and SPY drift.
