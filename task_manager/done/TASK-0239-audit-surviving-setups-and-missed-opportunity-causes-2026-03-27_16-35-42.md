# Task Record

- ID: TASK-0239
- Title: Audit surviving setups and missed opportunity causes
- Status: done
- Priority: critical
- Dependencies: [TASK-0237]
- Created At: 2026-03-27 16:35:42
- Updated At: 2026-06-03 18:30:00

## Summary
- Explain why stale `Wall Hunter` direction was downgraded to `UNKNOWN`, audit the surviving month trades one by one, and quantify why the rest of the opportunity clusters did not convert into executed trades on the fixed one-month `USDJPY` window.

## Context
- The user explicitly asked for a root-cause explanation, not a protective patch.
- TASK-0237 removed two large distortions:
- stale `Wall Hunter` continuation direction
- missing stable `rearm_key` / `setup_family_key` in `v2`
- After those fixes, the system became much cleaner, but edge is still negative and many potential rows still do not become trades.

## Scope
- In scope:
- explain the logic behind stale-direction downgrade versus recomputing a fresh wall direction
- audit the three surviving month trades
- quantify the top root reasons for non-executed opportunity rows
- identify the next root blocker after stale direction and duplicate same-family entries
- Out of scope:
- multi-symbol work
- broad parameter tuning

## Constraints
- Analysis must stay tied to real `USDJPY` one-month evidence.
- No blind loosening of filters.

## Done Criteria
- [ ] Root-cause explanation is recorded.
- [ ] Surviving trades are audited one by one.
- [ ] Missed opportunity causes are quantified from the month audit.
- [ ] Next root blocker is clearly identified.

## Validation
- Required checks:
- analyze `task0239_v2_active_smoke_prewar_1m_audit`
- compare month and focused-day reruns from TASK-0237

## Expected Output / Changed Files
- Files expected to change:
- this task file
- `task_manager/index.md`

## Final Report
- Outcome summary:
- Main findings:
- Validation result:
- Changed files:
- Follow-up or blocker:

## Progress Notes
- One-month candle audit was rerun with the current fixed `v2` path:
- run id: `task0239_v2_active_smoke_prewar_1m_audit`
- result: `3` trades, `profit factor = 0.0`, net `-14.54`
- Top root reasons for rows that did not become valid executed setups on the month audit:
- `ITEE_UNCERTAIN = 672`
- `D1_RANGE = 538`
- `NO_TRIGGER = 418`
- `ASIA_WINDOW_INSUFFICIENT_CANDLES = 141`
- `WAIT_H4_RANGE = 136`
- `WAIT_H1_BEARISH_FLIP = 128`
- `SWEEP_DIRECTION_CONFLICT_WITH_H4_ZONE = 88`
- `NO_SWEEP = 31`
- `RR_BELOW_FLOOR = 20`
- `GHOST_SL_INVALID_FOR_SIDE = 20`
- `SL_FALLBACK_TO_AVANDRA = 17`
- Surviving month trades:
- `2026-01-29 SELL`: wall had no valid strong side path, TP fell back to `Avandra`, trade ended breakeven.
- `2026-02-09 BUY`: wall was fallback-only, `Ghost` stop was invalid for side, stop fell back to `Avandra`, trade stopped out.
- `2026-02-25 SELL`: `ITEE` was still `Choppy_Wait`, allowed only through `D1_RANGE_TO_AVANDRA`, TP again fell back to `Avandra`, trade stopped out.
- This means the next root blocker is no longer stale wall direction or repeated same-family re-entry.
- The next blocker is weak setup geometry on the surviving trades:
- wall path too often degrades to fallback-only
- `Ghost` often provides side-invalid stop geometry
- `Avandra` fallback TP/SL is carrying too much of the setup


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Reason: work superseded or already delivered in later tasks; kept for project history only.
- Do not reopen unless new evidence contradicts the successor tasks listed below.
- Successors: Successor: TASK-0240, TASK-0245 through TASK-0254.
