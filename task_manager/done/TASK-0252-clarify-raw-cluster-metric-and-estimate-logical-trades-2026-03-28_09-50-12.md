# Task Record

- ID: TASK-0252
- Title: Clarify raw cluster metric and estimate logical trades
- Status: done
- Priority: high
- Dependencies: [TASK-0251]
- Created At: 2026-03-28 09:50:12
- Updated At: 2026-03-28 09:50:12

## Summary
- Explain the raw-cluster method, define the movement numbers, and estimate logical trade count and approximate trade duration inside the main USDJPY monthly clusters.

## Context
- The user asked what the amplitude numbers mean, what the reversal threshold means, how raw opportunities were detected, and how many trades per cluster would be reasonable.

## Scope
- In scope:
- explain amplitude and reversal threshold
- explain the raw opportunity detection rule
- estimate reasonable trade count and approximate trade duration inside the main raw clusters
- Out of scope:
- code changes

## Constraints
- Analytical task only.

## Assumptions
- Major raw clusters use the same primary threshold from TASK-0251: `1.0` JPY reversal on `M15`.
- Internal logical trade windows are approximated by same-direction sublegs using a smaller `0.4` JPY threshold.
- A “logical” trade window is further filtered to sublegs with amplitude at least `0.7` JPY and duration at least `1` hour.

## Done Criteria
- [x] Terms are explained clearly.
- [x] Detection rule is explained clearly.
- [x] Main clusters have approximate trade-count and duration estimates.

## Validation
- Required checks:
- raw `USDJPY_M15.csv` analysis
- no code changes
- Before/after comparison required: no
- Tests or commands to run:
- inline analytical scripts only
- Behavior that must remain unchanged:
- no code or config changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0252-clarify-raw-cluster-metric-and-estimate-logical-trades-2026-03-28_09-50-12.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- confusing full market-leg duration with single-trade duration
- Sensitive logic that needs extra review:
- internal subleg threshold choice
- Rollback or containment note:
- analytical task only

## Execution Notes
- Important references:
- `backtest/output/task0246b_v2_active_fast_prewar_1m_entryindexfix/raw_data/USDJPY_M15.csv`

## Final Report
- Outcome summary:
- The amplitude number written next to each raw cluster is the absolute price distance between the start pivot and the end pivot of that major market leg.
- Example:
- amplitude `4.979` on `USDJPY` means price moved about `4.979` yen from the start pivot to the end pivot of that raw leg.

- Main findings:
- “Reversal threshold of `1.0` JPY” means:
- a raw major swing is not considered finished until price reverses at least `1.0` yen from the current extreme
- this is a swing-detection rule, not a stop-loss rule and not a trade-entry rule
- Why the cluster dates span multiple days:
- those timestamps mark the full market leg
- a single trade should usually capture only a piece of that leg, not the entire leg
- How raw opportunities were detected:
- Step 1: extract major swing legs on `M15` with `1.0` JPY reversal
- Step 2: inside each major leg, split the structure again with a smaller `0.4` JPY reversal
- Step 3: count only same-direction internal pushes with at least `0.7` JPY amplitude and at least `1` hour duration as “logical” trade windows
- This gives a ceiling that is still practical for a structured robot and avoids counting every tiny push as a separate trade

- Estimated logical trade count and rough trade duration for the top raw clusters:
- `2026-01-29 17:45 -> 2026-02-09 01:15`, full leg duration about `151.5` hours
- raw internal same-direction pushes: `12`
- logical trade windows: about `8`
- typical single-trade duration inside this leg: about `3.5` to `20.5` hours
- `2026-02-09 01:15 -> 2026-02-11 08:00`, full leg duration about `54.75` hours
- raw internal same-direction pushes: `7`
- logical trade windows: about `4`
- typical single-trade duration: about `1.5` to `8.25` hours
- `2026-02-17 11:00 -> 2026-02-20 11:00`, full leg duration about `72` hours
- raw internal same-direction pushes: `5`
- logical trade windows: about `4`
- typical single-trade duration: about `2.5` to `18.25` hours
- `2026-02-23 03:00 -> 2026-02-25 13:45`, full leg duration about `58.75` hours
- raw internal same-direction pushes: `6`
- logical trade windows: about `3`
- typical single-trade duration: about `1.25` to `14` hours
- `2026-02-11 15:30 -> 2026-02-12 05:30`, full leg duration about `14` hours
- raw internal same-direction pushes: `3`
- logical trade windows: about `1`
- typical single-trade duration: about `1.75` hours

- Validation result:
- Numbers were derived directly from raw `M15` candles without changing any code.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0252-clarify-raw-cluster-metric-and-estimate-logical-trades-2026-03-28_09-50-12.md`

- Follow-up or blocker:
- This trade-count estimate is an analytical ceiling, not a promise that every internal push should be tradable.
- The next useful step is to compare these logical windows with what each of the four modules emitted inside the same timestamps.
