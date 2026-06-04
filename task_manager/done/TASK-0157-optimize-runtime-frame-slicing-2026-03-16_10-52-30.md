# TASK-0157

- ID: TASK-0157
- Title: Optimize runtime frame slicing
- Status: done
- Priority: critical
- Dependencies: [TASK-0156]
- Created At: 2026-03-16 10:52:30
- Updated At: 2026-06-03 18:30:00

## Summary
- Remove avoidable normalization and index-reset work from per-bar timeframe slicing in the blueprint runtime path.

## Context
- The backtest still slices `D1/H4/H1/M15` frames on every entry bar.
- Current slicing normalizes frames and resets indexes every time even when the frames are already normalized and reused.

## Scope
- In scope:
- Normalize reusable timeframe frames once per symbol.
- Use no-reset slicing on the hot path.
- Prove output stability on the smoke window.
- Out of scope:
- Strategy rule changes.

## Done Criteria
- [x] Per-bar slicing does less copying.
- [ ] Smoke-window trade output stays unchanged.
- [ ] Timing and tests are recorded.

## Attempt Summary
- Added one-time normalization and no-reset slicing for reusable timeframe frames.
- Trade output stayed unchanged on the smoke window.
- Timing did not improve in a stable way; the optimized path sometimes regressed because the end-to-end runtime did not benefit consistently.
- The code experiment was reverted to keep the runtime path stable.

## Technical Blocker
- Current frame slicing is not the dominant cost by itself; end-to-end runtime is more sensitive to downstream bundle/build costs and surrounding orchestration.
- Any further work on this path needs deeper instrumentation before another code change.

## Outputs
- No production code from this attempt remains active.


## Closure (2026-06-03)
- Status changed to **done** during TASK-0277 housekeeping on branch cursor.
- Note: Partial delivery; TASK-0156/0158 continued performance work.
