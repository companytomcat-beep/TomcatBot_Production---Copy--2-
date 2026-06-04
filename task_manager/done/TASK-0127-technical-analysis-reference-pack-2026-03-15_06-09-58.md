# Task Template

- ID: TASK-0127
- Title: Build internal technical-analysis reference pack for base calculations
- Status: done
- Priority: high
- Dependencies: []
- Created At: 2026-03-15 06:09:58
- Updated At: 2026-06-03 18:30:00

## Summary
- Create a small, deterministic reference pack of candles + expected outputs to validate base technical calculations.
- Cover swing detection, sweep detection, BOS/CHoCH, liquidity levels, and FVG detection.
- Provide a simple validation harness (tests or script) that compares code output against the expected results.

## Context
- The user does not have an external trading reference and wants to verify that base technical calculations are correct.
- Core concerns: swing highs/lows, sweeps, liquidity pools, BOS/CHoCH, FVGs.
- We need a self-contained, deterministic way to validate these calculations without relying on subjective chart reading.

## Scope
- In scope:
  - Build minimal synthetic candle scenarios (10–30 candles each) for the following:
    - Clear trend with obvious swings
    - Range with equal highs/lows
    - Clean BOS
    - Clean CHoCH
    - Sweep + reclaim
    - Clean FVG (bullish/bearish)
    - No-signal control cases
  - Define expected outputs for each scenario:
    - Swing indexes and prices
    - BOS/CHoCH events (type, index, direction)
    - Sweep events (type, index, direction)
    - Liquidity levels (top N prices + type)
    - FVG zones (range + status)
  - Add a validation harness:
    - Prefer `pytest` tests under `tests/` if existing test suite is used.
    - Otherwise, create a small runnable script that prints pass/fail with diffs.
  - Document the reference pack and how to run it.

- Out of scope:
  - No tuning of thresholds or strategy behavior.
  - No refactor of production logic.
  - No change to live/backtest runtime paths.

## Constraints
- The validation pack must be deterministic and not depend on external data.
- Do not change algorithm logic; only add tests/docs/fixtures.
- Keep fixtures small and human-readable (JSON or Python lists).

## Assumptions
- `pytest` is available and used by the repo tests.
- Synthetic candles will be created with correct OHLC rules and timestamps.

## Done Criteria
- [ ] Reference scenarios are created with expected outputs.
- [ ] Validation harness compares actual output to expected output.
- [ ] The pack covers all base calculations (swing, sweep, BOS/CHoCH, liquidity, FVG).
- [ ] Documentation explains scenarios and how to run validations.

## Validation
- Required checks:
  - Run the new validation harness and confirm all scenarios pass.
- Before/after comparison required: no
- Tests or commands to run:
  - `pytest tests/test_ta_reference_pack.py` (or the chosen path)
- Behavior that must remain unchanged:
  - All production calculations and signals.

## Expected Output / Changed Files
- Files expected to be created:
  - `tests/fixtures/ta_reference_cases.json` (or `.py`)
  - `tests/test_ta_reference_pack.py`
  - `documentation/strategy_review/13-technical-analysis-reference-pack.md`
- Files expected to change:
  - `documentation/strategy_review/README.md` (add the new report)
- Files that must remain unchanged:
  - Core strategy logic files in `core/`

## Risks / Regression Watch
- Possible failure modes:
  - Expected outputs are not aligned with the actual code logic.
  - Scenarios are too short and don’t trigger the desired condition.
- Sensitive logic that needs extra review:
  - Equality handling in pivots and sweep logic.
  - Tick/pip size dependency.

## Execution Notes
- Suggested implementation path:
  - Start with 2–3 scenarios and validate output manually by reading code paths.
  - Expand to the full set once the harness is stable.
  - Keep expected outputs minimal but precise.
- Code areas to inspect first:
  - `core/itee/pivots.py`
  - `core/avandra_v9/pivots.py`
  - `core/sl_finder_ghost/pivots.py`
  - `core/wall_hunter/pivots.py`
  - `core/wall_hunter/structure.py`
  - `core/wall_hunter/sweeps.py`
  - `core/wall_hunter/ob_fvg.py`
  - `core/avandra_v9/poi.py`
  - `core/sl_finder_ghost/bias.py`
  - `core/sl_finder_ghost/anchors.py`

## Handoff Notes
- This task is registered by the planning chat and is intended for execution by a separate executor.
- The executor should not change production behavior; only create validation assets.
- If any expected output cannot be stabilized, document the exact code reason and adjust the scenario.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Low priority vs TASK-0268/0269 module docs; partial coverage exists in tests/golden fixtures.
