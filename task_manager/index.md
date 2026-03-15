# Task Index

| ID | Title | Status | Priority | Dependencies | File |
|---|---|---|---|---|---|
| TASK-0001 | ?????? ????? ??? ????? | done | ???? | [] | task_manager/done/TASK-0001-setup-task-manager-2026-03-12_08-42-23.md |
| TASK-0002 | ?????????? ????? ???? ? ?????? ??? ????? | done | ???? | [TASK-0001] | task_manager/done/TASK-0002-task-manager-rules-2026-03-12_08-48-00.md |
| TASK-0003 | ????? ??? ??????? ? ???????? task manager ?? ??????? | done | high | [TASK-0001, TASK-0002] | task_manager/done/TASK-0003-rename-task-files-to-english-2026-03-12_08-51-18.md |
| TASK-0100 | Define fixed baseline windows and symbols pack | done | critical | [] | task_manager/done/TASK-0100-fixed-baseline-pack-2026-03-12_09-00-09.md |
| TASK-0101 | Implement release gate checker for promotion | done | critical | [TASK-0100] | task_manager/done/TASK-0101-release-gate-checker-2026-03-12_09-00-09.md |
| TASK-0102 | Create per-symbol profile workflow | done | high | [TASK-0100] | task_manager/done/TASK-0102-per-symbol-profile-workflow-2026-03-12_09-00-09.md |
| TASK-0103 | Automate daily reject-reasons analysis | done | high | [TASK-0100] | task_manager/done/TASK-0103-daily-reject-analysis-2026-03-12_09-00-09.md |
| TASK-0104 | Enforce one-variable-per-iteration experiment protocol | done | high | [TASK-0100] | task_manager/done/TASK-0104-single-variable-protocol-2026-03-12_09-00-09.md |
| TASK-0105 | Enforce out-of-sample walk-forward checks | done | high | [TASK-0100] | task_manager/done/TASK-0105-oos-walk-forward-gate-2026-03-12_09-00-09.md |
| TASK-0106 | Continuous execution-physics audit reports | done | high | [TASK-0100] | task_manager/done/TASK-0106-execution-audit-continuous-2026-03-12_09-00-09.md |
| TASK-0107 | Shadow vs live automatic divergence report | done | medium | [TASK-0100] | task_manager/done/TASK-0107-shadow-live-divergence-2026-03-12_09-00-09.md |
| TASK-0108 | Safe rollback protocol with tagged checkpoints | done | medium | [] | task_manager/done/TASK-0108-safe-rollback-tags-2026-03-12_09-00-09.md |
| TASK-0109 | Actionable dashboard alerts and runbook links | done | medium | [TASK-0101,TASK-0103] | task_manager/done/TASK-0109-dashboard-actionable-alerts-2026-03-12_09-00-09.md |
| TASK-0110 | Wire post-backtest analytics automation and commit package | done | critical | [TASK-0100, TASK-0101, TASK-0103, TASK-0106, TASK-0107, TASK-0109] | task_manager/done/TASK-0110-wire-post-backtest-analytics-and-commit-2026-03-12_09-41-16.md |
| TASK-0111 | Fix time-management age calculation and false hard-limit closes | done | critical | [] | task_manager/done/TASK-0111-fix-time-mgmt-age-bars-and-hard-limit-false-close-2026-03-12_10-43-08.md |
| TASK-0112 | Fix release/oos gate readers for current backtest report schema | done | critical | [] | task_manager/done/TASK-0112-fix-release-and-oos-gate-schema-compat-2026-03-12_10-43-08.md |
| TASK-0113 | Stabilize ITEE golden fixture parity (MSE target band) | done | high | [] | task_manager/done/TASK-0113-stabilize-itee-golden-fixture-mse-2026-03-12_10-43-08.md |
| TASK-0114 | Exception hygiene hardening on hot paths | done | high | [] | task_manager/done/TASK-0114-exception-hygiene-hot-path-hardening-2026-03-12_10-43-08.md |
| TASK-0115 | Blueprint funnel diagnosis and controlled gating tune | done | high | [TASK-0111, TASK-0113] | task_manager/done/TASK-0115-blueprint-funnel-diagnosis-and-gating-tune-2026-03-12_10-43-08.md |
| TASK-0116 | Build statistical validation pack for real-money readiness | done | high | [TASK-0112, TASK-0115] | task_manager/done/TASK-0116-statistical-validation-pack-for-real-money-2026-03-12_10-43-08.md |
| TASK-0117 | Calibrate execution-cost realism (spread/slippage/commission/swap) | done | medium | [TASK-0116] | task_manager/done/TASK-0117-execution-cost-model-realism-calibration-2026-03-12_10-43-08.md |
| TASK-0118 | Unify config contracts and feature-flag clarity | done | medium | [TASK-0112] | task_manager/done/TASK-0118-config-contracts-and-feature-flag-clarity-2026-03-12_10-43-08.md |
| TASK-0119 | Real-money readiness scoreboard and governance | done | high | [TASK-0112, TASK-0116, TASK-0118] | task_manager/done/TASK-0119-real-money-readiness-scoreboard-and-governance-2026-03-12_10-43-08.md |
| TASK-0120 | Report task manager status and summary | done | low | [] | task_manager/done/TASK-0120-task-manager-status-report-2026-03-13_02-31-50.md |
| TASK-0121 | Select and execute top-priority open task | done | high | [TASK-0115] | task_manager/done/TASK-0121-execute-top-priority-open-task-2026-03-13_02-45-31.md |
| TASK-0122 | Review backtest path and identify slowdown causes | done | high | [] | task_manager/done/TASK-0122-backtest-path-review-and-slowdown-analysis-2026-03-13_04-39-21.md |
| TASK-0123 | Analyze optimization impact on live engine vs backtest | done | high | [TASK-0122] | task_manager/done/TASK-0123-live-vs-backtest-optimization-impact-analysis-2026-03-13_06-58-46.md |
| TASK-0124 | Optimize shared runtime speed across live engine and backtest | done | high | [TASK-0122, TASK-0123] | task_manager/done/TASK-0124-optimize-shared-runtime-speed-live-and-backtest-2026-03-13_07-11-50.md |
| TASK-0125 | Remove legacy scoring path and AI config/code without changing active blueprint behavior | in_progress | high | [] | task_manager/in_progress/TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md |
| TASK-0126 | Explain Codex skills | done | low | [] | task_manager/done/TASK-0126-explain-codex-skills-2026-03-15_02-58-26.md |
| TASK-0127 | Build internal technical-analysis reference pack for base calculations | todo | high | [] | task_manager/todo/TASK-0127-technical-analysis-reference-pack-2026-03-15_06-09-58.md |

Last Updated: 2026-03-15 06:09:58








