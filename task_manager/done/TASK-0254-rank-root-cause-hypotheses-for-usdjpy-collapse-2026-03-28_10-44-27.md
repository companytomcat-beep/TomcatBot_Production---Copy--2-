# Task Record

- ID: TASK-0254
- Title: Rank root-cause hypotheses for USDJPY collapse
- Status: done
- Priority: critical
- Dependencies: [TASK-0245, TASK-0251, TASK-0252, TASK-0253]
- Created At: 2026-03-28 10:44:27
- Updated At: 2026-03-28 10:44:27

## Summary
- Rank the most likely root causes behind the severe USDJPY underperformance and near-zero opportunity capture.

## Context
- The user wants a probability-ordered list of the main reasons behind the collapse.
- The goal is to decide whether the problem is likely data corruption, broken calculations, or a deeper coordinator/contract issue.

## Scope
- In scope:
- rank root-cause hypotheses by probability
- support each hypothesis with current evidence
- separate high-probability causes from lower-probability ones
- Out of scope:
- code changes

## Constraints
- Analytical task only.

## Assumptions
- Evidence base is the current USDJPY one-month investigations already completed in TASK-0245 through TASK-0253.

## Done Criteria
- [x] Root-cause hypotheses are ranked.
- [x] Each item has short evidence and confidence.
- [x] Low-probability hypotheses are clearly separated from high-probability ones.

## Validation
- Required checks:
- consistency with existing investigation artifacts
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- no code changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- overstating a hypothesis without enough evidence
- Sensitive logic that needs extra review:
- distinction between module defects and coordination defects
- Rollback or containment note:
- analytical task only

## Execution Notes
- Important references:
- `task_manager/done/TASK-0245-audit-wall-strong-path-collapse-and-itee-uncertainty-on-usdjpy-clusters-2026-03-28_05-44-30.md`
- `task_manager/done/TASK-0251-audit-raw-usdjpy-opportunity-count-vs-bot-coverage-2026-03-28_09-26-53.md`
- `task_manager/done/TASK-0252-clarify-raw-cluster-metric-and-estimate-logical-trades-2026-03-28_09-50-12.md`
- `task_manager/done/TASK-0253-trace-logical-usdjpy-windows-to-module-misses-2026-03-28_10-09-41.md`

## Final Report
- Outcome summary:
- The most likely root cause is not broken raw price data.
- The highest-probability failure is a deep semantic mismatch between the four-module outputs and the active coordinator contract, especially around `ITEE` regime gating and how `v2` interprets “uncertain / range / wait” states.
- The second strongest sign is that the robot is not just undertrading; it is often aligning in the wrong direction relative to strong raw windows.

- Main findings:
- Ranked root-cause hypotheses:

- `1. بسیار محتمل: خرابی معنایی در قرارداد هماهنگ‌ساز و نگاشت خروجی ماژول‌ها`
- Confidence: very high
- Why:
- From about `20` logical raw windows, only `1` window was even seen by the robot, and that one visible window was seen in the wrong direction.
- `ITEE`-family blockers dominate `14` out of `20` logical windows.
- This is too systematic to be random noise.
- Interpretation:
- The main failure is likely in how module outputs are turned into executable meaning, not merely in isolated module arithmetic.

- `2. بسیار محتمل: قرارداد فعلی ITEE بیش از حد سخت‌گیر یا اشتباه‌تعبیر شده`
- Confidence: very high
- Why:
- Dominant blockers are:
- `ITEE_UNCERTAIN`
- `D1_RANGE`
- `WAIT_H4_RANGE`
- `WAIT_H1_BEARISH_FLIP`
- Large raw windows such as:
- `2026-02-18 02:45 -> 2026-02-18 21:00`
- `2026-02-23 19:00 -> 2026-02-24 09:00`
- were blocked primarily by `ITEE` paths, not by stop-loss or execution physics.
- Interpretation:
- Either `ITEE` is classifying regime too pessimistically on real data, or `v2` is interpreting valid `ITEE` states as hard blocks when they should remain tradable.

- `3. خیلی محتمل: آواندرا روی داده واقعی خیلی کمتر از انتظار ماشه می‌سازد`
- Confidence: high
- Why:
- `NO_TRIGGER` is the dominant blocker on `5` of the `20` logical windows and appears repeatedly even on strong raw legs.
- On several meaningful windows, `ITEE` was not the main blocker; `Avandra` simply never converted the move into an entry event.
- Interpretation:
- The trigger contract on real market flow may be too strict, or one or more of its prerequisites are being fed in a distorted way.

- `4. محتمل: تعریف «جهت فرصت» در ربات با جهت واقعی موج خام ناسازگار شده`
- Confidence: high
- Why:
- The only actually seen-and-traded logical window in the month was a `SELL` inside a raw `UP` window.
- Even if some countertrend probes are legitimate, seeing the lone visible window in the opposite direction is a major red flag.
- Interpretation:
- There may be a deep mismatch between:
- raw market leg direction
- `ITEE` bias meaning
- `Wall Hunter` structural path meaning
- `Fusion` final side decision

- `5. محتمل: وال هانتر هنوز از نظر معنای جهت و هدف کاملاً تثبیت نشده`
- Confidence: medium-high
- Why:
- We already fixed multiple real `Wall Hunter` bugs:
- stale direction
- weak-path semantics
- target-type semantics
- Yet `WALL_PATH_SIDE_CONFLICT` still appears on real missed windows.
- Interpretation:
- `Wall Hunter` is no longer the top bottleneck, but it is still part of the misalignment stack.

- `6. متوسط: محاسبات خود ماژول‌ها روی داده واقعی در بعضی شاخه‌ها هنوز لغزش دارند`
- Confidence: medium
- Why:
- Raw synthetic lab passed cleanly, so the modules are not obviously broken in all cases.
- But the lab cannot fully prove that every real-market branch behaves correctly.
- Interpretation:
- There may still be real-data-only defects inside module internals, especially in branches not covered by the lab scenarios.
- This is plausible, but the evidence currently points more strongly to coordination than to total module failure.

- `7. کم‌احتمال تا متوسط: داده خام به‌طور بنیادی غلط به ماژول‌ها می‌رسد`
- Confidence: low-medium
- Why it is not the top suspect:
- We already fixed the open-candle contamination bug and some stale-structure bugs.
- Raw candles themselves produce coherent large market legs.
- Synthetic raw-module lab behaved defensibly.
- Interpretation:
- There can still be local feed-shaping bugs, but there is not enough evidence that the entire data stream is fundamentally wrong.

- `8. کم‌احتمال: محاسبات پایه به‌کل خراب‌اند`
- Confidence: low
- Why:
- If core calculations were broadly broken, the synthetic raw-module audit would likely have failed much more often than it did.
- Also, several isolated bugs were fixed and their effects were coherent, not random.
- Interpretation:
- The system looks semantically miswired, not numerically collapsed everywhere.

- `9. خیلی کم‌احتمال: مشکل اصلی فقط سخت‌افزار یا کندی بک‌تست است`
- Confidence: very low
- Why:
- Runtime is bad, but runtime slowness cannot explain why only `1` of `20` logical windows was seen and that in the wrong direction.
- This is a quality problem first, speed problem second.

- Practical conclusion:
- The most likely deep root is:
- `ITEE / Avandra / Wall / Fusion` semantic contract mismatch on real market data
- not “raw feed is completely wrong”
- not “all module math is garbage”
- not “backtest is only slow”

- Validation result:
- Ranking is consistent with completed investigations in:
- `TASK-0245`
- `TASK-0251`
- `TASK-0252`
- `TASK-0253`
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0254-rank-root-cause-hypotheses-for-usdjpy-collapse-2026-03-28_10-44-27.md`

- Follow-up or blocker:
- The next highest-value move is to audit three real raw windows in depth:
- one `ITEE_UNCERTAIN` window
- one `D1_RANGE` window
- one `NO_TRIGGER` window
- and reconstruct all four module outputs candle-by-candle inside those windows.
