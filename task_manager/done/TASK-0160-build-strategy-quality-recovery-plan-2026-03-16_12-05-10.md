# TASK-0160

- ID: TASK-0160
- Title: Build strategy quality recovery plan
- Status: done
- Priority: critical
- Dependencies: [TASK-0140, TASK-0143, TASK-0146, TASK-0153, TASK-0159]
- Created At: 2026-03-16 12:05:10
- Updated At: 2026-03-16 12:08:24

## Summary
- Define a precise execution plan for raising strategy quality by isolating module, orchestration, and execution bugs before any major redesign.

## Context
- Current USDJPY results show weak quality, asymmetry between buy and sell behavior, clustered duplicate signals, and missed high-range days.
- The user wants a clear plan to recover strategy quality without restarting the project from zero.

## Scope
- In scope:
- Build a phased technical recovery plan.
- Define diagnostics, validation gates, and expected outputs for each phase.
- Out of scope:
- Immediate code changes.

## Done Criteria
- [x] A complete phased plan is documented.
- [x] Validation and acceptance criteria are explicit.
- [x] Risks and restart criteria are stated.

## Recovery Plan
- Phase 0: freeze benchmark windows, symbol, config hash, and comparison protocol.
- Phase 1: add full per-candle observability for module outputs and orchestration decisions.
- Phase 2: verify each module against golden fixtures and directional/level contracts.
- Phase 3: audit orchestrator gates, state transitions, duplicate suppression, RR guard, and post-fill reanchor behavior.
- Phase 4: compare raw opportunity waves versus executed trades and missed high-range days.
- Phase 5: repair exit logic and side asymmetry, especially buy-side degradation and TP under-realization.
- Phase 6: run controlled regression matrix on fixed windows and accept only changes that improve both quality and stability.

## Acceptance Gates
- No change is accepted without before/after comparison on the fixed baseline windows.
- Candidate-wave count, executed-trade count, PF, expectancy, drawdown, and side split must all be reviewed together.
- Restart is considered only if module contracts cannot be stabilized after the forensic pass.

## Outputs
- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0160-build-strategy-quality-recovery-plan-2026-03-16_12-05-10.md`
