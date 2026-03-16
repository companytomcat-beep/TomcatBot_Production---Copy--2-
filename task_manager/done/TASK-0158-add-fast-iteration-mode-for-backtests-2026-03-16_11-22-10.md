# TASK-0158

- ID: TASK-0158
- Title: Add fast iteration mode for backtests
- Status: done
- Priority: critical
- Dependencies: [TASK-0156, TASK-0157]
- Created At: 2026-03-16 11:22:10
- Updated At: 2026-03-16 11:28:14

## Summary
- Add a fast iteration mode for repeated debugging backtests by suppressing avoidable runtime log noise and allowing post-backtest analytics to be skipped.

## Context
- Repeated short backtests still spend several seconds in post-backtest subprocess tools.
- High-frequency info logs from accepted blueprint signals and trade management actions add runtime noise and make long loops harder to inspect.

## Scope
- In scope:
- Add an explicit backtest switch to skip post-backtest analytics.
- Keep high-frequency runtime logs quiet by default, with an opt-in override.
- Validate on the USDJPY smoke window.
- Out of scope:
- Strategy rule changes.

## Done Criteria
- [x] Fast iteration mode can skip post-backtest analytics.
- [x] High-frequency logs are quiet by default.
- [x] Smoke-window runtime is measured and output remains stable.

## Changes Made
- Added `backtest.post_backtest_analytics_enabled` with default enabled.
- Added `--skip-post-backtest` to the backtest runner for faster debug loops.
- Quieted accepted blueprint signal logs by default; they now follow the existing blueprint verbose-decision switch.
- Added `execution.verbose_management_logs` and moved high-frequency management action logs behind it.

## Validation
- `python -m pytest tests/test_strategy_blueprint_runtime_bridge.py tests/test_trade_guardian.py tests/test_time_management.py tests/test_trade_management_rr.py tests/test_backtest_main_loop_metrics.py tests/test_backtest_execution_realism.py tests/test_config.py tests/test_config_contracts.py`
- Result: `53 passed`
- Smoke run:
- `python backtest/run_backtest.py --start 2026-02-24 --end 2026-02-27 --window-id PREWAR_SMOKE --label PREWAR_SMOKE --symbols USDJPY --timeframe M15 --run-id usdjpy_stage_trace_smoke_fastiter_20260316_1125 --stage-trace --runtime-profile --skip-post-backtest`
- Output remained stable at `7` trades and unchanged profit factor versus the comparison smoke run.
- Wall time on the fast-iteration run was `34.522s`.

## Outputs
- Changed files:
- `core/strategy_blueprint/runtime_bridge.py`
- `execution_layer/trade_guardian.py`
- `core/config_loader.py`
- `backtest/run_backtest.py`
- `main.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `tests/test_trade_guardian.py`
- Output report:
- `backtest/output/usdjpy_stage_trace_smoke_fastiter_20260316_1125/backtest_report.json`
