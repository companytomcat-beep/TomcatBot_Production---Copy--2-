# TASK-0119

- ID: TASK-0119
- Title: Real-money readiness scoreboard and governance
- Status: done
- Priority: high
- Dependencies: [TASK-0112, TASK-0116, TASK-0118]
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-13 07:07:14

## Summary
- Need a formal readiness scorecard to track progress toward production capital.
- Goal: weighted readiness model with automatic updates after each validation cycle.

## Done Criteria
- [x] Create weighted scorecard with explicit thresholds for 70/85/100 readiness bands.
- [x] Implement tool to refresh readiness score from latest reports.
- [x] Document governance policy for GO/NO_GO promotion.
- [x] Produce machine-readable readiness snapshot in runtime/reports.

## Progress Notes
- Added weighted readiness model + governance policy doc:
  - `docs/real_money_readiness_scoreboard.md`
- Implemented lightweight updater tool:
  - `tools/update_readiness_score.py`
- Added auto-refresh hook in validation cycle:
  - `tools/run_validation_pack.py` (`--update-readiness`)
- Added deterministic unit tests:
  - `tests/test_update_readiness_score.py`
- Generated machine-readable snapshot:
  - `runtime/reports/readiness_score_latest.json`
  - latest score: `53.7077` (`NOT_READY`, governance=`NO_GO`)

## Output / Changed Files
- docs/real_money_readiness_scoreboard.md
- tools/update_readiness_score.py
- runtime/reports/readiness_score_latest.json

## Execution Notes
- Governance layer for objective promotion decisions.
