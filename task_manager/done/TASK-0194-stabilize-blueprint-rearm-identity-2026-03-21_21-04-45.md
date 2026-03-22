# TASK-0194

- ID: TASK-0194
- Title: Stabilize blueprint rearm identity for duplicate controls
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0193]
- Created At: 2026-03-21 21:04:45
- Updated At: 2026-03-21 21:10:14

## Summary
- Define one stable identity for repeated blueprint setups so cooldown and same-family gates stop re-arming the same regime on every bar.

## Context
- `TASK-0193` proved the active burst survived because both duplicate-control identities were unstable:
  - cooldown followed timestamp-based `signal_id`
  - same-family gating followed absolute entry-price ATR buckets
- Real run evidence on `2026-02-09 12:15..15:45 UTC` showed:
  - `15` accepted `BUY` signals
  - `15 / 15` unique effective dedup keys
  - `15 / 15` unique setup-family keys
- A direct sample from `blueprint_candle_audit.csv` shows the emitted entries changed every bar while the underlying `entry_zone` repeated across a much smaller set of zones.

## Scope
- In scope:
  - define a stable blueprint rearm key from structural setup context instead of per-bar timestamps or emitted entries
  - wire that key into cooldown dedup
  - wire the same identity into same-family gating when present
  - add focused regression coverage
- Out of scope:
  - changing strategy thresholds
  - touching portfolio risk or time management
  - rerunning the full month unless a short focused validation is insufficient

## Constraints
- Keep the slice narrow and reversible.
- Do not remove diagnostic `signal_id`; use a separate stable identity for gating.
- Legacy non-blueprint signals must keep their current behavior.

## Assumptions
- Repeated setup zones are the right local identity anchor for the active blueprint path.
- A stable identity may still allow distinct zones inside the same session to trade independently.

## Done Criteria
- [ ] Blueprint signals carry a stable rearm identity separate from `signal_id`.
- [ ] Dedup cooldown prefers the stable identity when available.
- [ ] Same-family gate prefers the stable identity when available.
- [ ] Focused validation was executed and recorded.

## Validation
- Required checks:
- targeted unit tests for runtime bridge, dedup, and same-family wiring
- one focused USDJPY burst backtest or equivalent narrow validation
- Before/after comparison required: yes
- If yes, compare:
- accepted/executed burst behavior against the prior `TASK-0193` reconstruction
- Tests or commands to run:
- `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py tests/test_signal_dedup.py tests/test_backtest_same_side_family_gate.py -q`
- optional focused backtest on the audited burst window
- Behavior that must remain unchanged:
- non-blueprint dedup and family-gate behavior

## Expected Output / Changed Files
- Files expected to change:
- `core/strategy_blueprint/runtime_bridge.py`
- `core/signal_dedup.py`
- `backtest/run_backtest.py`
- `tests/test_strategy_blueprint_runtime_bridge.py`
- `tests/test_signal_dedup.py`
- `tests/test_backtest_same_side_family_gate.py`
- `task_manager/in_progress/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md`
- `task_manager/index.md`
- Files expected to be created:
- this task file

## Risks / Regression Watch
- Possible failure modes:
- stable key may be too coarse and suppress materially distinct setups
- stable key may still be too fine and fail to collapse the burst
- Sensitive logic that needs extra review:
- blueprint `entry_zone` contract
- dedup precedence when both `signal_id` and stable identity exist

## Handoff Notes
- If the focused validation shows overblocking or no measurable collapse, record the exact mismatch and stop without broadening the change.

## Result
- Added a stable blueprint rearm identity in `core/strategy_blueprint/runtime_bridge.py`.
- The new key is built from:
  - symbol and side
  - `entry_zone` timeframe, kind, and rounded bounds
  - AVANDRA `h4_zone` and `killzone`
  - ITEE `entry_reason` and `combined_bias`
- Blueprint signals now keep:
  - diagnostic `signal_id`
  - stable `rearm_key`
  - stable `setup_family_key`
- `core/signal_dedup.py` now prefers the stable rearm identity over `signal_id` when present.
- `backtest/run_backtest.py` now prefers an explicit signal `setup_family_key` over the old entry-price ATR bucket when evaluating same-family limits.

## Validation Result
- Targeted tests:
  - `python -m pytest -p no:cacheprovider tests/test_strategy_blueprint_runtime_bridge.py tests/test_signal_dedup.py tests/test_backtest_same_side_family_gate.py -q`
  - Result: `35 passed`
- Focused real-data backtest:
  - `python backtest/run_backtest.py --symbols USDJPY --config-path config/profiles/usdjpy_single_symbol_calibration.yaml --start 2026-01-20 --end 2026-02-09T16:00:00+00:00 --window-id TASK0194_PREBURST --label TASK0194_PREBURST --run-id task0194_preburst_20260321_210445 --skip-post-backtest --log-level INFO`
  - Run directory:
    - `backtest/output/task0194_preburst_20260321_210445`
- Focused burst evidence versus the prior corrected month run from `TASK-0191`:
  - `2026-02-09 12:15..15:45 UTC` `SIGNAL_DEDUP_BLOCK`: `0 -> 11`
  - repeated rearm keys collapsed to two stable zone identities:
    - `156.455000..156.455000`
    - `156.643000..156.646000`
  - BUY trades linked by signal time in that burst: `10 -> 3`
- Whole focused rerun summary:
  - generated signals: `13`
  - dedup blocks: `25`
  - same-family open-position blocks: `1`
  - total trades: `11`

## Risks / Limitations
- `blueprint_candle_audit.csv` still records pre-dedup blueprint acceptance, so raw `SIGNAL_ACCEPTED` counts in that file do not yet show the post-dedup collapse directly.
- This slice validated the local burst behavior on real data, but did not yet rerun the full one-month USDJPY calibration to measure PF and drawdown impact end to end.
