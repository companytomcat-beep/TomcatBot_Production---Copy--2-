- ID: TASK-0267
- Title: Create code-only offline copy
- Status: done
- Priority: medium
- Dependencies: []
- Created At: 2026-04-20 02:41:38
- Updated At: 2026-04-20 02:46:37

## Summary
- Create a lightweight offline copy of the project that keeps source code, config, tests, and useful docs while excluding large generated artifacts and historical data.

## Context
- The user needs a portable copy for an offline system to continue code work.
- The current workspace contains large generated content, especially in `backtest/output`, plus local runtime artifacts such as logs, virtual environment files, caches, and databases.

## Scope
- In scope:
- create a new sibling folder containing the lightweight copy
- exclude large generated and local-only artifacts
- verify the copied folder size and key contents
- update task-manager records

- Out of scope:
- changing project source behavior
- deleting anything from the original workspace

## Constraints
- Keep the original project untouched.
- Preserve code, configuration, tests, and documentation needed for offline development.
- Exclude heavy or machine-local artifacts such as virtual environments, logs, databases, caches, backtest outputs, and historical data.

## Assumptions
- The offline system needs code-focused content, not local runtime state.
- A new sibling folder is safer than modifying the current workspace.

## Done Criteria
- [x] A lightweight copy is created successfully.
- [x] Large generated and local-only files are excluded from the copy.
- [x] A quick verification of size and core folders is recorded.
- [x] Task-manager records are updated.

## Validation
- Required checks:
- compare original and copied top-level sizes
- confirm excluded heavy paths are absent in the copy
- Before/after comparison required: yes
- If yes, compare:
- original workspace size versus copied workspace size
- Tests or commands to run:
- file and folder size scan
- top-level existence and absence checks
- Behavior that must remain unchanged:
- original workspace files and structure

## Expected Output / Changed Files
- Files expected to change:
- `task_manager/index.md`
- `task_manager/done/TASK-0267-create-code-only-offline-copy-2026-04-20_02-41-38.md`

- Files expected to be created:
- `C:\Users\Administrator\Desktop\vs code projects\TomcatBot_Production_CodeOnly_Clean_2026-04-20_02-41-38`

- Files that must remain unchanged:
- project source files in the original workspace

## Risks / Regression Watch
- Possible failure modes:
- accidentally excluding needed source or config files
- accidentally copying a heavy nested artifact path
- Sensitive logic that needs extra review:
- mixed code/output areas such as `backtest`
- Rollback or containment note:
- if verification fails, keep the copy isolated and do not use it as the offline handoff

## Execution Notes
- Suggested implementation path:
- scan heavy paths first
- copy with explicit exclusions
- run a post-copy verification pass
- Code areas to inspect first:
- `.gitignore`
- `backtest`
- top-level generated artifact folders
- Important references:
- `AGENTS.md`
- `task_manager/TASK_TEMPLATE.md`

## Handoff Notes
- If execution cannot finish, the blocker and exact technical reason must be recorded.

## Final Report
- Outcome summary:
- A clean offline-friendly copy was created at `C:\Users\Administrator\Desktop\vs code projects\TomcatBot_Production_CodeOnly_Clean_2026-04-20_02-41-38`.
- The temporary first-pass copy was removed, leaving only the final clean copy.

- Main findings:
- The original workspace size is about `1534.1 MB`.
- The final offline copy size is about `3.8 MB`.
- Total saved size is about `1530.3 MB` (`99.75%` reduction).
- Confirmed excluded from the final copy:
- `venv`
- `logs`
- `data_history`
- `backtest/output`
- `.git`
- `.env`
- `bot_data.db`
- `bot_state.db`
- all `__pycache__` directories

- Validation result:
- Size comparison completed successfully.
- Exclusion checks passed successfully.
- The final copy exists and the temporary intermediate copy does not exist.

- Changed files:
- `task_manager/index.md`
- `task_manager/done/TASK-0267-create-code-only-offline-copy-2026-04-20_02-41-38.md`

- Follow-up or blocker:
- No blocker.
- The final copy is ready to be transferred to the offline system.
