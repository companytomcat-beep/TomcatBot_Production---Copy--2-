# Task Template

- ID: TASK-0176
- Title: Capture symbol selection rules and candidates
- Status: done
- Priority: high
- Dependencies: [TASK-0175]
- Created At: 2026-03-21 07:32:17
- Updated At: 2026-03-21 07:32:17

## Summary
- Capture the user's clarified validation rules and provide an initial ten-symbol candidate list for later approval.

## Context
- The user clarified that `profit factor 10` must be achieved on real historical market data, not on synthetic data.
- Synthetic data is only for behavior-specific validation such as swing detection, high/low identification, or open-trade management correctness.
- The user asked for ten liquid, opportunity-rich, robot-friendly symbols to review and approve.

## Scope
- In scope:
- capture the real-data vs synthetic-data validation split
- propose ten candidate symbols aligned with liquidity and opportunity criteria
- preserve this for the final automation prompt

- Out of scope:
- changing product code
- changing active symbol configuration
- writing the final automation prompt in this step

## Constraints
- Keep the interpretation faithful to the user's clarification.
- Prefer liquid major FX pairs and one high-liquidity metal already present in project configs.
- Do not treat synthetic-data success as evidence of profitability.

## Assumptions
- The current project should avoid broker-fragile or structurally constrained pairs such as pegged or difficult-to-access markets in the first ten-symbol pack.
- The initial symbol pack should favor high-liquidity G10 pairs plus gold.

## Done Criteria
- [x] The clarified validation rule is captured.
- [x] A ten-symbol candidate list is proposed.
- [x] No unrelated project files are changed.
- [x] Task-manager records are updated.

## Validation
- Required checks:
- reread `AGENTS.md` - done
- inspect current local symbol/config context - done
- review current official market references for FX/gold liquidity - done
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- all project source code and runtime behavior

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0176-capture-symbol-selection-rules-and-candidates-2026-03-21_07-32-23.md`

- Files expected to be created:
- `task_manager/done/TASK-0176-capture-symbol-selection-rules-and-candidates-2026-03-21_07-32-23.md`

- Files that must remain unchanged:
- all non-task-manager project files

## Risks / Regression Watch
- Possible failure modes:
- choosing pairs with high turnover but poor retail execution characteristics
- adding too many correlated pairs too early and distorting symbol-by-symbol evaluation
- Sensitive logic that needs extra review:
- symbol-profile isolation
- correlation and exposure guards
- gold-specific spread and volatility handling
- Rollback or containment note:
- onboard symbols one by one and keep approval explicit before changing active configs

## Execution Notes
- Suggested implementation path:
- use the approved list as the future onboarding queue
- validate each symbol independently before enabling the next one
- keep synthetic-data tests focused on feature correctness only
- Code areas to inspect first:
- `config/config.yaml`
- `config/config.yaml.pre_curated`
- `task_manager/index.md`
- Important references:
- `AGENTS.md`
- BIS FX turnover summary for April 2025
- Bank of England UK FX turnover survey for October 2025
- New York Fed FX volume survey for October 2025
- World Gold Council liquidity references for 2025

## Handoff Notes
- Candidate symbols proposed for user approval:
- `EURUSD`
- `USDJPY`
- `GBPUSD`
- `XAUUSD`
- `AUDUSD`
- `USDCAD`
- `USDCHF`
- `EURJPY`
- `GBPJPY`
- `AUDJPY`
