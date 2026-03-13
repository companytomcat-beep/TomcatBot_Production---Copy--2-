# TASK-0112

- ID: TASK-0112
- Title: Fix release/oos gate readers for current backtest report schema
- Status: done
- Priority: critical
- Dependencies: []
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-12 10:57:19

## Summary
- Release gate and OOS gate tools can read wrong fields after report schema changes.
- This can produce false FAIL/PASS outcomes and invalid promotion decisions.
- Goal: schema-compatible readers with backward-compatible fallback.

## Done Criteria
- [x] release_gate_check reads metrics from summary with fallback to legacy top-level fields.
- [x] check_oos_walk_forward reads temporal_validation fields correctly for current report shape.
- [x] Add tests for both legacy and current report schemas.
- [x] post_backtest_analytics gate outputs match real run metrics.

## Output / Changed Files
- tools/release_gate_check.py
- tools/check_oos_walk_forward.py
- tests/test_release_gate_schema.py
- tests/test_oos_gate_schema.py
- docs/gates_schema_compat.md

## Execution Notes
- No trading logic change; evaluation correctness only.
