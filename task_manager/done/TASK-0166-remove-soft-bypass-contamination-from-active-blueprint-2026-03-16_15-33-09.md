- ID: TASK-0166
- Title: Remove soft-bypass contamination from active blueprint contract
- Status: done
- Priority: critical
- Dependencies: [TASK-0165]
- Created At: 2026-03-16 15:33:09
- Updated At: 2026-03-16 15:35:43

## Summary
- Remove the proven soft-bypass contamination from the active blueprint contract so quality analysis reflects the actual four-module strategy instead of hidden entry overrides.

## Context
- The active config still had `itee_soft_entry_*` and `state_soft_entry_*` enabled.
- One-month pre-war audit showed accepted signals where `ITEE` explicitly said `entry_ready=False` with `entry_reason=D1_RANGE`.
- The user explicitly asked to stop softening filters and to clean legacy ambiguity from the active strategy contract.

## Scope
- In scope:
- register this audit/fix slice
- remove active config soft-bypass knobs from `config/config.yaml`
- validate with a one-month USDJPY pre-war rerun
- compare before/after trade count and quality
- Out of scope:
- removing the soft-bypass code path from runtime entirely
- unrelated threshold tuning

## Constraints
- No blind threshold tuning.
- Keep module logic unchanged in this slice.
- Only remove proven contract contamination from the active config.

## Assumptions
- The active backtests are using `config/config.yaml`.
- A one-month pre-war rerun is sufficient to validate the direct impact of this contract cleanup.

## Done Criteria
- [ ] Implementation is complete and matches the requested outcome.
- [ ] No unrelated code or config is changed.
- [ ] Validation steps were executed and results were recorded.
- [ ] Risks, limitations, or follow-up items were documented if applicable.

## Validation
- Required checks:
- compare the existing one-month pre-war run against a no-soft-bypass rerun
- rerun the same one-month window with the cleaned active config
- Before/after comparison required: yes
- If yes, compare:
- accepted `D1_RANGE` signals
- total trades
- profit factor
- max drawdown

## Expected Output / Changed Files
- Files expected to change:
- `config/config.yaml`
- `task_manager/index.md`
- Files expected to be created:
- this task file
- Files that must remain unchanged:
- module engine code

## Risks / Regression Watch
- Possible failure modes:
- trade count may fall after removing low-quality bypass entries
- some older tuning profiles may still carry the same contamination
- Sensitive logic that needs extra review:
- runtime soft-bypass code paths still exist even if the active contract is cleaned
- Rollback or containment note:
- if needed, restore the removed config keys from git diff only for controlled A/B testing

## Execution Notes
- Suggested implementation path:
- remove active soft-bypass keys
- rerun one-month pre-war USDJPY
- record the delta against the previous audited baseline
- Important references:
- `backtest/output/task0166_prewar_1m_itee_window_fix_20260316_1525/backtest_report.json`
- `backtest/output/task0166_prewar_1m_no_soft_bypass_20260316_1605/backtest_report.json`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Result
- Proven contamination was removed from the active contract:
- removed `strategy_blueprint.itee_soft_entry_*`
- removed `strategy_blueprint.state_soft_entry_*`
- The active one-month pre-war USDJPY rerun confirmed the effect on the real config path.

## Validation Run
- Reference contaminated run:
- `backtest/output/task0166_prewar_1m_itee_window_fix_20260316_1525/backtest_report.json`
- Clean confirmation run on active config:
- `backtest/output/task0166_prewar_1m_active_clean_20260316_1636/backtest_report.json`

## Measured Delta
- accepted blueprint signals: `43 -> 32`
- accepted `D1_RANGE` soft-bypass entries: `11 -> 0`
- total trades: `13 -> 10`
- profit factor: `0.114679 -> 0.166509`
- net profit: `-138.37 -> -94.21`
- max drawdown pct: `4.33 -> 3.32`
- win rate pct: `30.77 -> 40.00`

## Interpretation
- The active contract was still letting low-quality `D1_RANGE` entries pass through hidden soft-bypass gates.
- Those entries were hurting quality more than helping throughput.
- Cleaning the contract improved quality metrics even though trade count fell.

## Changed Files
- `config/config.yaml`
- `task_manager/index.md`
- `task_manager/done/TASK-0166-remove-soft-bypass-contamination-from-active-blueprint-2026-03-16_15-33-09.md`
