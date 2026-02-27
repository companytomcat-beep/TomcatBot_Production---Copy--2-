# Taskboard - Scan Remediation (Exclude Item 4)

## Scope
- Based on full-project scan findings.
- Item 4 (strategy strictness tuning) is intentionally excluded by request.
- Goal: fix technical issues with minimal behavior risk and full test validation.

## Tasks

### TSB-01 (CRITICAL) - True Incremental Fetch
- Status: DONE
- Problem: incremental mode pulls near-full window each cycle, not lightweight probe.
- Targets:
  - `core/data_engine.py`
  - `tests/test_incremental_fetch_count.py` (new)
- Acceptance:
  - probe-sized fetch on healthy cache.
  - bounded backfill fetch only when cache is stale.

### TSB-02 (HIGH) - Dry-Run Spread Gate Parity
- Status: DONE
- Problem: dry-run uses legacy absolute spread path; live/backtest use normalized points.
- Targets:
  - `main_dry_run_pipeline.py`
- Acceptance:
  - dry-run validates spread with same normalized points logic used in live/backtest.

### TSB-03 (HIGH) - Config Hot Reload Reliability
- Status: DONE
- Problem: runtime config cache may not refresh after dashboard writes.
- Targets:
  - `core/config_loader.py`
  - `tests/test_config.py`
- Acceptance:
  - config reloads automatically when file mtime changes.
  - no manual `_loaded=False` needed during runtime updates.

### TSB-04 (HIGH) - Remove Artificial Liquidity Fabrication in Conservative Mode
- Status: DONE
- Problem: conservative mode still fabricates 1.01/0.99 synthetic levels.
- Targets:
  - `signal_layers/signal_generator.py`
  - `tests/test_liquidity_fallback_modes.py`
- Acceptance:
  - `LEGACY`: unchanged (fabrication allowed).
  - `OFF`: no fabrication.
  - `CONSERVATIVE`: no fabricated levels; only natural anchors.

### TSB-05 (MEDIUM) - Exception Hygiene in Hot Paths
- Status: DONE
- Problem: silent broad catches in key flow hide root cause.
- Targets:
  - `core/mtf_utils.py`
  - `core/config_loader.py`
  - (selective tightening in touched paths only)
- Acceptance:
  - touched broad catches either narrowed or instrumented with structured exception logging.

### TSB-06 (MEDIUM) - Trade Manager Log Throttling
- Status: DONE
- Problem: per-second info logs flood runtime output.
- Targets:
  - `main.py`
- Acceptance:
  - info logs only on state change / periodic heartbeat.
  - debug-level remains available.

### TSB-07 (MEDIUM) - Maintainability Cleanup in Touched Paths
- Status: DONE
- Problem: repeated logic raises drift risk.
- Targets:
  - `core/data_engine.py`
  - `main_dry_run_pipeline.py`
  - `signal_layers/signal_generator.py`
- Acceptance:
  - duplicated touched-path logic extracted/reused where safe.
  - no behavior change outside declared fixes.

## Execution Order
1. TSB-01
2. TSB-03
3. TSB-02
4. TSB-04
5. TSB-05
6. TSB-06
7. TSB-07

## Validation Plan
- `python -m pytest -q`
- targeted grep/log checks for changed paths
- no strategy-criteria tuning in this board

## Validation Results
- `python -m pytest -q` -> `214 passed`
- `venv\Scripts\python.exe -m pyright` -> `0 errors`
- `python main_dry_run_pipeline.py --skip-mt5` -> completed without crash
