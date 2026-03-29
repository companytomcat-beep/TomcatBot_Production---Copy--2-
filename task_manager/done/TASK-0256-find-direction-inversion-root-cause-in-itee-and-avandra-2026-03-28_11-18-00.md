# Task Record

- ID: TASK-0256
- Title: Find direction inversion root cause in ITEE and Avandra
- Status: done
- Priority: critical
- Dependencies: [TASK-0255]
- Created At: 2026-03-28 11:18:00
- Updated At: 2026-03-28 11:18:00

## Summary
- Inspect the code paths behind direction inversion in ITEE and side selection in Avandra on the audited USDJPY missed windows.

## Context
- The latest audits showed two concrete failure patterns:
- stale or inverted bearish context on strong raw upward windows
- buy-side selection by Avandra inside a strong raw downward window
- The user wants the actual reason in code, not just symptoms.

## Scope
- In scope:
- inspect ITEE direction semantics and mapping into blueprint v2
- inspect Avandra side selection and trigger prerequisites
- connect the code findings to the audited windows
- Out of scope:
- code changes unless a clear bug is proven

## Constraints
- Analytical task unless a confirmed code defect is identified.

## Assumptions
- Primary windows under inspection:
- `2026-02-18 02:45 -> 2026-02-18 21:00`
- `2026-02-23 19:00 -> 2026-02-24 09:00`
- `2026-02-10 10:00 -> 2026-02-10 18:15`

## Done Criteria
- [x] ITEE directional inversion path is traced to code.
- [x] Avandra side-selection mismatch path is traced to code.
- [x] Findings are linked back to the audited windows.

## Validation
- Required checks:
- code inspection
- artifact cross-check against prior audit output
- Before/after comparison required: no
- Tests or commands to run:
- none unless a bug fix is made
- Behavior that must remain unchanged:
- no unrelated code changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files unless a confirmed bug is fixed

## Risks / Regression Watch
- Possible failure modes:
- blaming the wrong layer between module output and fusion mapping
- Sensitive logic that needs extra review:
- enum and label mapping between module results and v2 adapters
- Rollback or containment note:
- analytical task only unless a hard bug is proven

## Execution Notes
- Important references:
- `core/itee`
- `core/avandra_v9`
- `core/strategy_blueprint_v2/adapters.py`
- `core/strategy_blueprint_v2/fusion.py`
- `task_manager/done/TASK-0255-persist-root-cause-view-and-open-three-missed-windows-2026-03-28_11-01-18.md`

## Final Report
- Outcome summary:
- The direction-collapse reasons were traced to concrete code paths.
- The evidence points to two real semantic design defects:
- ITEE uncertainty is promoted to a hard block too early
- Avandra side selection is zone-first and can override broader bearish context with a local buy trap bias

- Main findings:
- `ITEE` root cause:
- In [mtf.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/itee/mtf.py), line `36` every `D1 == RANGE` case is collapsed to `Choppy_Wait`.
- Only if both `H4` and `H1` point the same way does it upgrade to:
- `Range_Bullish_Probe`
- `Range_Bearish_Probe`
- Otherwise it stays blocked as `D1_RANGE`.
- Then in [engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/itee/engine.py), lines `190-197`, any `tes` between `50` and `70` is marked `uncertain`.
- Then in [adapters.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/strategy_blueprint_v2/adapters.py), lines `76-84`, `uncertain` is turned into an unconditional hard block before `entry_ready` can help.
- Practical meaning:
- a large real move can be happening
- `Avandra` can already be `SET-READY`
- but `v2` kills the setup because `ITEE` sits in `Choppy_Wait + uncertain`
- This is exactly what happened on `2026-02-18 02:45 -> 2026-02-18 21:00`
- Evidence on that window:
- `ITEE = CHOPPY_WAIT`
- `tes = 57.69`
- `blocking_reason = ITEE_UNCERTAIN`
- while `Avandra = SET-READY SELL`

- `Avandra` root cause:
- In [engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/avandra_v9/engine.py), lines `319-325`, side is chosen primarily from `h4_zone`:
- `PREMIUM -> SELL`
- `DISCOUNT -> BUY`
- only `EQUILIBRIUM` falls back to `sweep.side`
- This means `Avandra` is not fundamentally trend-first there; it is zone-first.
- Even more telling:
- `h4_bias` is computed at line `256`
- `h4_trend_label` is computed at line `260`
- but neither of them is used to choose the side
- That is a strong code smell and a likely root defect
- On the raw down window `2026-02-10 10:00 -> 2026-02-10 18:15`:
- `ITEE = SELL`
- `Wall Hunter = BEARISH_CONTINUATION`
- but `Avandra side = BUY`
- because `h4_zone = DISCOUNT`
- and `detect_sweep` in [trap_engine.py](/C:/Users/Administrator/Desktop/vs%20code%20projects/TomcatBot_Production%20-%20Copy%20(2)/core/avandra_v9/trap_engine.py), lines `101-117`, can classify a local reclaim below `ref_low` as `BUY`
- then `detect_displacement` at lines `163-177` requires a bullish trigger for that same expected side
- if that bullish trigger never appears, reason becomes `NO_TRIGGER`
- So inside a broader bearish raw leg, `Avandra` can lock onto a local countertrend buy-trap template and never produce the bearish setup that the rest of the stack is waiting for

- Window mapping back to code:
- `2026-02-18 02:45 -> 2026-02-18 21:00`
- blocked mainly by:
- `mtf.py` range collapse
- `engine.py` uncertain flag
- `adapters.py` hard uncertain block
- `2026-02-23 19:00 -> 2026-02-24 09:00`
- same `ITEE` range-collapse pattern
- plus `Avandra` stayed `OBSERVATION / NO_TRIGGER`
- `2026-02-10 10:00 -> 2026-02-10 18:15`
- side mismatch came from:
- `engine.py` zone-first side choice
- `trap_engine.py` local sweep classification

- Validation result:
- Findings were traced directly to the inspected source files and cross-checked against the three audited windows from TASK-0255.
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0256-find-direction-inversion-root-cause-in-itee-and-avandra-2026-03-28_11-18-00.md`

- Follow-up or blocker:
- The next code-level fix should not be random tuning.
- The two highest-value fixes are:
- soften or redesign the `ITEE_UNCERTAIN` hard block path in `v2`
- redesign `Avandra` side selection so `h4_trend_label` and/or higher-timeframe bias can veto a blind `DISCOUNT -> BUY` or `PREMIUM -> SELL` assignment
