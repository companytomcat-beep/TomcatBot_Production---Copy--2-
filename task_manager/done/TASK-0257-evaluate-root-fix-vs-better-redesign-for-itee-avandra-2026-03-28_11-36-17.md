# Task Record

- ID: TASK-0257
- Title: Evaluate root fix versus better redesign for ITEE and Avandra
- Status: done
- Priority: high
- Dependencies: [TASK-0256]
- Created At: 2026-03-28 11:36:17
- Updated At: 2026-03-28 11:36:17

## Summary
- Evaluate whether the two identified fixes are truly root-level and whether a better structural correction exists.

## Context
- The user asked whether softening `ITEE_UNCERTAIN` and redesigning Avandra side selection are genuinely root fixes or just partial patches.

## Scope
- In scope:
- assess the two proposed fixes
- compare them with a more structural redesign option
- state the recommended implementation order
- Out of scope:
- code changes

## Constraints
- Analytical task only.

## Assumptions
- Evidence base is TASK-0256 and the earlier USDJPY missed-window audits.

## Done Criteria
- [x] The two proposed fixes are assessed honestly.
- [x] A better structural option is identified if it exists.
- [x] A recommended execution order is given.

## Validation
- Required checks:
- consistency with current code findings
- Before/after comparison required: no
- Tests or commands to run:
- none
- Behavior that must remain unchanged:
- no code changes

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0257-evaluate-root-fix-vs-better-redesign-for-itee-avandra-2026-03-28_11-36-17.md`
- Files expected to be created:
- none
- Files that must remain unchanged:
- code files

## Risks / Regression Watch
- Possible failure modes:
- calling a local patch “root-level” when it only hides a deeper semantic issue
- Sensitive logic that needs extra review:
- contract boundaries between module output and coordinator meaning
- Rollback or containment note:
- analytical task only

## Execution Notes
- Important references:
- `task_manager/done/TASK-0256-find-direction-inversion-root-cause-in-itee-and-avandra-2026-03-28_11-18-00.md`

## Final Report
- Outcome summary:
- The two proposed changes are necessary but not the deepest possible fix.
- They are good first root-facing fixes, but the best structural correction is one level higher: redesigning the contract of responsibility between `ITEE`, `Avandra`, and `Fusion`.

- Main findings:
- Proposed fix 1:
- soften or redesign `ITEE_UNCERTAIN`
- This is root-facing, not superficial, because the current code turns a mid-confidence state directly into a hard block.
- But by itself it is not enough.
- If applied alone, it may simply let more bad or contradictory setups pass.

- Proposed fix 2:
- redesign `Avandra` side selection so higher-timeframe trend can veto blind `PREMIUM -> SELL` and `DISCOUNT -> BUY`
- This is also root-facing, because the current side selection is materially wrong for real windows and ignores already computed higher-timeframe trend context.
- This is stronger than a threshold tweak and should be done.

- Better structural correction:
- The best deeper fix is:
- `ITEE` should answer only: “is this side structurally allowed, disallowed, or conditional?”
- `Avandra` should answer only: “given an allowed side, do I have a valid trigger and entry geometry for that same side?”
- `Fusion` should not infer direction by reconciling two independently chosen sides after the fact.
- In other words:
- the stronger redesign is not just “soften uncertainty” and “change Avandra side”
- it is “make side ownership explicit”

- Recommended implementation order:
- `1.` Fix Avandra side ownership first.
- Why:
- current `zone-first` side choice is clearly wrong in audited real windows.
- `2.` Replace the hard `ITEE_UNCERTAIN` block with a three-state contract:
- `allowed`
- `conditional`
- `blocked`
- `3.` Then simplify `Fusion` so it consumes those explicit states instead of improvising around them.

- Practical conclusion:
- No, the two earlier fixes are not the final best redesign by themselves.
- Yes, they are still the correct next implementation moves.
- The better version is to implement them as part of a clearer ownership contract, not as isolated threshold edits.

- Validation result:
- No code changes were made.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0257-evaluate-root-fix-vs-better-redesign-for-itee-avandra-2026-03-28_11-36-17.md`

- Follow-up or blocker:
- The next code task should implement side ownership and a three-state ITEE gate together, not separately as ad hoc patches.
