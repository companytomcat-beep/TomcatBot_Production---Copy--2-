# Task Record

- ID: TASK-0269
- Title: Write deep docs for Avandra Ghost and Wall
- Status: done
- Priority: medium
- Dependencies: [TASK-0242, TASK-0245, TASK-0261, TASK-0265, TASK-0268]
- Created At: 2026-04-21 02:01:18
- Updated At: 2026-04-21 02:02:23

## Summary
- Write three deep module documents with the same depth and confidence-style used for `ITEE`, covering `AVANDRA`, `Ghost SL`, and `Wall Hunter`, and place them beside the existing strategy review docs.

## Context
- `TASK-0268` created the deep-dive baseline for `ITEE`.
- The user asked to do the same exact style and level of detail for the remaining three strategy modules.
- The new documents must explain:
  - plain-language purpose
  - code path and calculations
  - how to interpret outputs
  - strengths and weaknesses
  - confidence percentages for major outputs

## Scope
- In scope:
  - inspect current code for `AVANDRA`, `Ghost SL`, and `Wall Hunter`
  - inspect targeted tests and prior task findings where they affect confidence judgments
  - write three new markdown documents in `documentation/strategy_review`
  - update the review `README.md`
  - record a full final report in this same task file
- Out of scope:
  - changing live logic
  - changing thresholds or strategy behavior
  - backtest reruns beyond targeted module validation

## Constraints
- The documents must reflect the current code, not older architectural notes.
- Confidence percentages must be presented as trust in module outputs, not trade win probability.
- No strategy logic or configuration should be changed.

## Done Criteria
- [x] Deep doc for `AVANDRA` is written.
- [x] Deep doc for `Ghost SL` is written.
- [x] Deep doc for `Wall Hunter` is written.
- [x] `documentation/strategy_review/README.md` is updated.
- [x] Targeted module tests are executed and recorded.
- [x] Final report is stored in this same task file.

## Validation
- Required checks:
  - targeted module tests for `AVANDRA`, `Ghost SL`, and `Wall Hunter`
- Tests or commands to run:
  - `python -m pytest tests/test_avandra_gap_validation.py tests/test_avandra_sessions_asia_core.py tests/test_avandra_scoring.py tests/test_avandra_sweep_displacement_delta.py tests/test_avandra_poi_priority.py tests/test_avandra_golden_fixture.py tests/test_ghost_indicators.py tests/test_ghost_pivots_bias.py tests/test_ghost_anchors_grades.py tests/test_ghost_eq_levels.py tests/test_ghost_protocol_gates.py tests/test_ghost_golden_fixture.py tests/test_wall_hunter_indicators.py tests/test_wall_hunter_pivots.py tests/test_wall_hunter_structure.py tests/test_wall_hunter_ob_fvg.py tests/test_wall_hunter_sweeps.py tests/test_wall_hunter_engine.py tests/test_wall_hunter_golden_fixture.py -q`

## Expected Output / Changed Files
- Files expected to change:
  - `documentation/strategy_review/16-avandra-deep-dive.md`
  - `documentation/strategy_review/17-ghost-sl-deep-dive.md`
  - `documentation/strategy_review/18-wall-hunter-deep-dive.md`
  - `documentation/strategy_review/README.md`
  - `task_manager/index.md`
  - this task file

## Final Report
- Outcome summary:
  - Three deep-dive module documents were added for `AVANDRA`, `Ghost SL`, and `Wall Hunter`, matching the `ITEE` documentation style and adding module-specific confidence guidance.
- Main findings:
  - `AVANDRA` is strongest as a setup-construction engine, but its `side` output is materially more trustworthy than its `ready/not-ready` judgment or its pseudo-probability score.
  - `Ghost SL` is one of the most technically defensible modules in the bot; its strongest outputs are the final stop package, audit trail, and risk-distance calculation.
  - `Wall Hunter` is strongest as a structural map and weakest where it moves from structure into path projection; its projected-path output should be treated as heuristic guidance, not certainty.
  - Prior root-fix tasks materially affected the trust guidance:
    - `TASK-0242` improved `Ghost` by stopping premature lower-timeframe deletion under coherence disagreement.
    - `TASK-0245` improved `Wall Hunter` by repairing stale-direction handling.
    - `TASK-0261` and `TASK-0265` improved `AVANDRA` side selection and trigger recovery, while also exposing remaining quality dilution in setup promotion.
- Validation result:
  - `python -m pytest tests/test_avandra_gap_validation.py tests/test_avandra_sessions_asia_core.py tests/test_avandra_scoring.py tests/test_avandra_sweep_displacement_delta.py tests/test_avandra_poi_priority.py tests/test_avandra_golden_fixture.py tests/test_ghost_indicators.py tests/test_ghost_pivots_bias.py tests/test_ghost_anchors_grades.py tests/test_ghost_eq_levels.py tests/test_ghost_protocol_gates.py tests/test_ghost_golden_fixture.py tests/test_wall_hunter_indicators.py tests/test_wall_hunter_pivots.py tests/test_wall_hunter_structure.py tests/test_wall_hunter_ob_fvg.py tests/test_wall_hunter_sweeps.py tests/test_wall_hunter_engine.py tests/test_wall_hunter_golden_fixture.py -q` -> `65 passed`
- Changed files:
  - `documentation/strategy_review/16-avandra-deep-dive.md`
  - `documentation/strategy_review/17-ghost-sl-deep-dive.md`
  - `documentation/strategy_review/18-wall-hunter-deep-dive.md`
  - `documentation/strategy_review/README.md`
  - `task_manager/index.md`
  - `task_manager/done/TASK-0269-write-deep-docs-for-avandra-ghost-and-wall-2026-04-21_02-01-18.md`
- Follow-up or blocker:
  - The next logical documentation step is a second-pass refinement where each of these three docs gets one appendix with real `USDJPY` case studies from the monthly replay.
