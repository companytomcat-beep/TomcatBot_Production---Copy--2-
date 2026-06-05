# Task Index

## Open work (only these remain actionable)

| ID | Title | Status | Priority | File |
|---|---|---|---|---|
| TASK-0243 | Walk through full bot path (publish strategy doc) | todo | high | task_manager/todo/TASK-0243-walk-through-full-bot-path-from-data-to-execution-2026-03-27_19-05-00.md |
| TASK-0270 | Hybrid tick-data utilization system | todo | critical | task_manager/todo/TASK-0270-best-tick-data-utilization-system-2026-04-26_15-02-21.md |
| TASK-0271 | Low-drawdown exit architecture | todo | critical | task_manager/todo/TASK-0271-low-drawdown-exit-architecture-2026-04-26_15-09-25.md |

## Full history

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
| TASK-0125 | Remove legacy scoring path and AI config/code without changing active blueprint behavior | done | high | [] | task_manager/done/TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md |
| TASK-0126 | Explain Codex skills | done | low | [] | task_manager/done/TASK-0126-explain-codex-skills-2026-03-15_02-58-26.md |
| TASK-0127 | Build internal technical-analysis reference pack for base calculations | done | high | [] | task_manager/done/TASK-0127-technical-analysis-reference-pack-2026-03-15_06-09-58.md |
| TASK-0128 | ????? ????? ?????????? ?? ?????? ?????? ? ?????? ????? ? ????? | done | medium | [] | task_manager/done/TASK-0128-mt5-expert-feasibility-2026-03-15_07-25-43.md |
| TASK-0129 | Review task manager and report current status | done | low | [] | task_manager/done/TASK-0129-task-manager-review-report-2026-03-15_07-57-02.md |
| TASK-0130 | Close TASK-0125 if complete and confirm TASK-0129 priority | done | low | [TASK-0125, TASK-0129] | task_manager/done/TASK-0130-close-task-0125-and-confirm-task-0129-priority-2026-03-15_08-02-31.md |
| TASK-0131 | Complete remaining cleanup for TASK-0125 | done | high | [TASK-0125] | task_manager/done/TASK-0131-complete-task-0125-cleanup-2026-03-15_08-08-00.md |
| TASK-0132 | Plan war-window backtests and choose first symbol for per-symbol calibration | done | high | [TASK-0100, TASK-0102] | task_manager/done/TASK-0132-war-window-symbol-calibration-plan-2026-03-15_08-20-37.md |
| TASK-0133 | Freeze war backtest windows in UTC profile | done | high | [TASK-0132] | task_manager/done/TASK-0133-freeze-war-windows-utc-2026-03-15_08-32-54.md |
| TASK-0134 | Add exact date-range inputs and window id to backtest | done | critical | [TASK-0133] | task_manager/done/TASK-0134-add-exact-backtest-date-range-2026-03-15_08-32-54.md |
| TASK-0135 | Run USDJPY baseline and shock backtests | done | critical | [TASK-0134] | task_manager/done/TASK-0135-run-usdjpy-baseline-and-shock-backtests-2026-03-15_08-32-54.md |
| TASK-0136 | Build manual USDJPY profile from fixed-window review | done | high | [TASK-0135] | task_manager/done/TASK-0136-build-manual-usdjpy-profile-from-war-review-2026-03-15_08-32-54.md |
| TASK-0137 | Fix effective timeframe contract when blueprint is enabled | done | critical | [TASK-0118, TASK-0134] | task_manager/done/TASK-0137-fix-blueprint-timeframe-contract-2026-03-15_08-59-34.md |
| TASK-0138 | Remove legacy mtf_enabled option from config contract | done | critical | [TASK-0137] | task_manager/done/TASK-0138-remove-legacy-mtf-enabled-option-2026-03-15_09-00-58.md |
| TASK-0139 | Resume USDJPY war-window backtests after timeframe cleanup | done | critical | [TASK-0135, TASK-0138] | task_manager/done/TASK-0139-resume-usdjpy-war-window-backtests-2026-03-15_10-10-28.md |
| TASK-0140 | Debug USDJPY shock-window signal rejections and hidden bugs | done | critical | [TASK-0135, TASK-0138, TASK-0139] | task_manager/done/TASK-0140-debug-usdjpy-shock-window-rejections-2026-03-15_10-44-25.md |
| TASK-0141 | Review USDJPY shock-window trade count and profit-factor realism | done | high | [TASK-0140] | task_manager/done/TASK-0141-review-usdjpy-shock-window-stat-realism-2026-03-15_11-46-18.md |
| TASK-0142 | Raise safe lot cap and set RR floor to one | done | high | [TASK-0140, TASK-0141] | task_manager/done/TASK-0142-raise-safe-lot-cap-and-set-rr-floor-to-one-2026-03-15_11-57-08.md |
| TASK-0143 | Find shock-window trade throughput bottleneck | done | critical | [TASK-0140, TASK-0142] | task_manager/done/TASK-0143-find-shock-window-trade-throughput-bottleneck-2026-03-15_12-10-03.md |
| TASK-0144 | Run USDJPY pre-war 20-day backtest | done | high | [TASK-0134, TASK-0142, TASK-0143] | task_manager/done/TASK-0144-run-usdjpy-prewar-20d-backtest-2026-03-15_12-41-31.md |
| TASK-0145 | Audit pre-war 20-day opportunities and trades | done | high | [TASK-0144] | task_manager/done/TASK-0145-audit-prewar-20d-opportunities-and-trades-2026-03-15_13-22-10.md |
| TASK-0146 | Fix blueprint and ITEE holiday-gap bugs | done | critical | [TASK-0144, TASK-0145] | task_manager/done/TASK-0146-fix-blueprint-and-itee-holiday-gap-bugs-2026-03-15_13-28-57.md |
| TASK-0147 | Build stage tracing and overnight backtest loop | done | critical | [TASK-0134, TASK-0140, TASK-0143, TASK-0146] | task_manager/done/TASK-0147-build-stage-tracing-and-overnight-backtest-loop-2026-03-15_18-08-35.md |
| TASK-0148 | Optimize ITEE hot path for two-month backtests | done | critical | [TASK-0147] | task_manager/done/TASK-0148-optimize-itee-hot-path-for-two-month-backtests-2026-03-16_09-45-40.md |
| TASK-0149 | Assess acceptable profit factor for the current trading bot | done | medium | [] | task_manager/done/TASK-0149-assess-acceptable-profit-factor-2026-03-16_09-52-53.md |
| TASK-0150 | Assess reasonable single-symbol trade count for the current bot | done | medium | [] | task_manager/done/TASK-0150-assess-reasonable-single-symbol-trade-count-2026-03-16_10-01-39.md |
| TASK-0151 | Optimize Avandra hot path for backtest runtime | done | critical | [TASK-0148] | task_manager/done/TASK-0151-optimize-avandra-hot-path-for-backtest-runtime-2026-03-16_10-02-49.md |
| TASK-0152 | Estimate monthly USDJPY trades and opportunity count | done | medium | [] | task_manager/done/TASK-0152-estimate-usdjpy-monthly-trades-and-opportunities-2026-03-16_10-09-28.md |
| TASK-0153 | Deep critical-path bug audit for runtime and backtest | done | critical | [TASK-0146, TASK-0148, TASK-0151] | task_manager/done/TASK-0153-deep-critical-path-bug-audit-2026-03-16_10-20-25.md |
| TASK-0154 | Explain the meaning of opportunity cluster for USDJPY analysis | done | low | [] | task_manager/done/TASK-0154-explain-opportunity-cluster-meaning-2026-03-16_10-29-23.md |
| TASK-0155 | Assess whether current USDJPY trade count behavior is natural | done | low | [] | task_manager/done/TASK-0155-assess-naturalness-of-usdjpy-trade-count-2026-03-16_10-32-52.md |
| TASK-0156 | Optimize backtest main loop hot path | done | critical | [TASK-0151, TASK-0153] | task_manager/done/TASK-0156-optimize-backtest-main-loop-hot-path-2026-03-16_10-35-45.md |
| TASK-0157 | Optimize runtime frame slicing | done | critical | [TASK-0156] | task_manager/done/TASK-0157-optimize-runtime-frame-slicing-2026-03-16_10-52-30.md |
| TASK-0158 | Add fast iteration mode for backtests | done | critical | [TASK-0156, TASK-0157] | task_manager/done/TASK-0158-add-fast-iteration-mode-for-backtests-2026-03-16_11-22-10.md |
| TASK-0159 | Run USDJPY pre-war one-month backtest and quality analysis | done | critical | [TASK-0134, TASK-0140, TASK-0146, TASK-0158] | task_manager/done/TASK-0159-run-usdjpy-prewar-1m-backtest-and-quality-analysis-2026-03-16_11-35-20.md |
| TASK-0160 | Build strategy quality recovery plan | done | critical | [TASK-0140, TASK-0143, TASK-0146, TASK-0153, TASK-0159] | task_manager/done/TASK-0160-build-strategy-quality-recovery-plan-2026-03-16_12-05-10.md |
| TASK-0161 | Clean active runtime and config from legacy strategy contamination | done | critical | [TASK-0159, TASK-0160] | task_manager/done/TASK-0161-clean-main-and-config-from-legacy-strategy-contamination-2026-03-16_12-30-30.md |
| TASK-0162 | Remove dead legacy wrapper files | done | critical | [TASK-0161] | task_manager/done/TASK-0162-remove-dead-legacy-wrapper-files-2026-03-16_14-10-37.md |
| TASK-0163 | Log raw module outputs and orchestrator decisions per candle | done | critical | [TASK-0160, TASK-0161, TASK-0162] | task_manager/done/TASK-0163-log-raw-module-outputs-and-orchestrator-decisions-per-candle-2026-03-16_14-15-39.md |
| TASK-0164 | Run pre-war baseline audit and dissect zero-candidate days | done | critical | [TASK-0163, TASK-0159] | task_manager/done/TASK-0164-run-prewar-baseline-audit-and-dissect-zero-candidate-days-2026-03-16_14-39-14.md |
| TASK-0165 | Audit ITEE D1-range and Avandra trigger/conflict paths | done | critical | [TASK-0164] | task_manager/done/TASK-0165-audit-itee-d1-range-and-avandra-trigger-conflict-paths-2026-03-16_14-45-06.md |
| TASK-0166 | Remove soft-bypass contamination from active blueprint contract | done | critical | [TASK-0165] | task_manager/done/TASK-0166-remove-soft-bypass-contamination-from-active-blueprint-2026-03-16_15-33-09.md |
| TASK-0167 | Stop Avandra no-trigger setups from promoting to conditional | done | critical | [TASK-0165, TASK-0166] | task_manager/done/TASK-0167-stop-avandra-no-trigger-from-promoting-to-conditional-2026-03-17_00-23-47.md |
| TASK-0168 | Block ITEE and Avandra direction conflicts in active blueprint execution | done | critical | [TASK-0165, TASK-0166, TASK-0167] | task_manager/done/TASK-0168-block-itee-avandra-direction-conflicts-2026-03-17_00-32-24.md |
| TASK-0169 | Instrument and classify ITEE-Avandra semantic mismatch | done | critical | [TASK-0165, TASK-0167, TASK-0168] | task_manager/done/TASK-0169-instrument-and-classify-itee-avandra-semantic-mismatch-2026-03-17_00-47-01.md |
| TASK-0170 | Fix explicit D1-range contract in active blueprint runtime | done | critical | [TASK-0165, TASK-0169] | task_manager/done/TASK-0170-fix-explicit-d1-range-contract-2026-03-17_01-02-58.md |
| TASK-0171 | Fix Ghost weekend-gap false data errors in active blueprint flow | done | critical | [TASK-0165, TASK-0170] | task_manager/done/TASK-0171-fix-ghost-weekend-gap-false-data-errors-2026-03-17_01-15-38.md |
| TASK-0172 | Make same-side open-position limit setup-family aware | done | critical | [TASK-0165, TASK-0171] | task_manager/done/TASK-0172-make-same-side-limit-setup-family-aware-2026-03-17_01-29-33.md |
| TASK-0173 | Design hourly automation prompt | done | high | [TASK-0165, TASK-0172] | task_manager/done/TASK-0173-design-hourly-automation-prompt-2026-03-21_06-39-44.md |
| TASK-0174 | Capture goal-driven automation cycle | done | high | [TASK-0172, TASK-0173] | task_manager/done/TASK-0174-capture-goal-driven-automation-cycle-2026-03-21_06-52-19.md |
| TASK-0175 | Capture macro goals for hourly automation | done | high | [TASK-0172, TASK-0174] | task_manager/done/TASK-0175-capture-macro-goals-for-hourly-automation-2026-03-21_07-20-41.md |
| TASK-0176 | Capture symbol selection rules and candidates | done | high | [TASK-0175] | task_manager/done/TASK-0176-capture-symbol-selection-rules-and-candidates-2026-03-21_07-32-23.md |
| TASK-0177 | Draft hourly autonomous automation prompt | done | high | [TASK-0172, TASK-0176] | task_manager/done/TASK-0177-draft-hourly-autonomous-automation-prompt-2026-03-21_07-41-53.md |
| TASK-0178 | Refine automation with USDJPY priority and layer scan | done | high | [TASK-0177] | task_manager/done/TASK-0178-refine-automation-with-usdjpy-priority-and-layer-scan-2026-03-21_07-56-48.md |
| TASK-0181 | Add project scan and deep layer analysis to automation | done | high | [TASK-0178] | task_manager/done/TASK-0181-add-project-scan-and-deep-layer-analysis-to-automation-2026-03-21_10-22-49.md |
| TASK-0179 | Fix setup-family key granularity for same-side gate | done | critical | [TASK-0165, TASK-0172] | task_manager/done/TASK-0179-fix-setup-family-key-granularity-2026-03-21_10-00-43.md |
| TASK-0180 | Fix correlation guard to count distinct symbols | done | critical | [TASK-0165, TASK-0179] | task_manager/done/TASK-0180-fix-correlation-guard-to-count-distinct-symbols-2026-03-21_10-18-25.md |
| TASK-0182 | Finalize condensed hourly automation prompt | done | high | [TASK-0181] | task_manager/done/TASK-0182-finalize-condensed-hourly-automation-prompt-2026-03-21_10-26-12.md |
| TASK-0183 | Audit symbol-risk cap and isolate single-symbol calibration profile | done | critical | [TASK-0165, TASK-0180] | task_manager/done/TASK-0183-audit-symbol-risk-cap-and-isolate-calibration-profile-2026-03-21_10-29-41.md |
| TASK-0184 | Finalize portfolio-risk audit package | done | high | [TASK-0165, TASK-0180, TASK-0183] | task_manager/done/TASK-0184-finalize-portfolio-risk-audit-package-2026-03-21_11-02-47.md |
| TASK-0185 | Build loss-cluster and time-management audit for isolated USDJPY run | done | high | [TASK-0165, TASK-0183] | task_manager/done/TASK-0185-build-loss-cluster-time-management-audit-2026-03-21_12-03-27.md |
| TASK-0186 | Trace time-management non-engagement on 2026-02-09 USDJPY buy burst | done | critical | [TASK-0165, TASK-0185] | task_manager/done/TASK-0186-trace-time-mgmt-non-engagement-on-2026-02-09-burst-2026-03-21_13-04-47.md |
| TASK-0187 | Capture emitted blueprint signal levels in candle audit | done | high | [TASK-0165, TASK-0186] | task_manager/done/TASK-0187-capture-emitted-blueprint-signal-levels-in-candle-audit-2026-03-21_14-05-25.md |
| TASK-0188 | Audit signal-to-fill geometry on USDJPY burst lead buy | done | high | [TASK-0165, TASK-0187] | task_manager/done/TASK-0188-audit-signal-to-fill-geometry-on-usdjpy-burst-2026-03-21_15-04-16.md |
| TASK-0189 | Quantify blueprint entry-fill contract mismatch | done | high | [TASK-0165, TASK-0188] | task_manager/done/TASK-0189-quantify-blueprint-entry-fill-contract-mismatch-2026-03-21_16-04-01.md |
| TASK-0190 | Add explicit blueprint entry-anchor mode | done | high | [TASK-0165, TASK-0189] | task_manager/done/TASK-0190-blueprint-entry-anchor-mode-2026-03-21_17-05-50.md |
| TASK-0191 | Isolate backtest audit summary output and rerun USDJPY calibration | done | high | [TASK-0165, TASK-0190] | task_manager/done/TASK-0191-isolate-backtest-audit-summary-output-2026-03-21_18-03-06.md |
| TASK-0192 | Re-audit loss clusters on signal-bar-close USDJPY run | done | high | [TASK-0165, TASK-0185, TASK-0186, TASK-0191] | task_manager/done/TASK-0192-reaudit-loss-clusters-on-signal-bar-close-run-2026-03-21_19-02-21.md |
| TASK-0193 | Audit blueprint re-arm and dedup keys on corrected burst | done | high | [TASK-0165, TASK-0191, TASK-0192] | task_manager/done/TASK-0193-audit-blueprint-rearm-and-dedup-keys-on-corrected-burst-2026-03-21_20-05-32.md |
| TASK-0194 | Stabilize blueprint rearm identity for duplicate controls | done | critical | [TASK-0165, TASK-0193] | task_manager/done/TASK-0194-stabilize-blueprint-rearm-identity-2026-03-21_21-04-45.md |
| TASK-0195 | Rerun USDJPY month after stable blueprint rearm key | done | high | [TASK-0165, TASK-0194] | task_manager/done/TASK-0195-rerun-usdjpy-month-after-stable-rearm-2026-03-21_22-02-56.md |
| TASK-0196 | Expose stable rearm identity in candle audit | done | high | [TASK-0165, TASK-0195] | task_manager/done/TASK-0196-expose-rearm-identity-in-candle-audit-2026-03-21_23-05-16.md |
| TASK-0197 | Rerun USDJPY month with explicit rearm telemetry | done | high | [TASK-0165, TASK-0196] | task_manager/done/TASK-0197-rerun-usdjpy-month-with-explicit-rearm-telemetry-2026-03-22_00-02-39.md |
| TASK-0198 | Link blueprint accepted rows to downstream block reasons | done | high | [TASK-0165, TASK-0197] | task_manager/done/TASK-0198-link-blueprint-accepted-rows-to-downstream-block-reasons-2026-03-22_01-03-15.md |
| TASK-0199 | Classify surviving buy-burst accepted rows with direct downstream links | done | high | [TASK-0165, TASK-0198] | task_manager/done/TASK-0199-classify-buy-burst-downstream-blocks-2026-03-22_02-02-46.md |
| TASK-0200 | Audit executed burst loss mechanics for surviving USDJPY keys | done | high | [TASK-0195, TASK-0199] | task_manager/done/TASK-0200-audit-executed-burst-loss-mechanics-2026-03-22_03-03-30.md |
| TASK-0201 | Audit upstream structure of surviving USDJPY burst losses | done | high | [TASK-0197, TASK-0200] | task_manager/done/TASK-0201-audit-upstream-structure-of-surviving-usdjpy-bursts-2026-03-22_04-06-15.md |
| TASK-0202 | Expose accepted ITEE regime context in burst audit | done | high | [TASK-0201] | task_manager/done/TASK-0202-expose-accepted-itee-regime-context-in-burst-audit-2026-03-22_05-05-56.md |
| TASK-0203 | Block uncertain explicit D1-range contract | done | high | [TASK-0165, TASK-0202] | task_manager/done/TASK-0203-block-uncertain-explicit-d1-range-contract-2026-03-22_06-05-02.md |
| TASK-0204 | Block explicit D1-range entries beyond Avandra zone | done | high | [TASK-0165, TASK-0203] | task_manager/done/TASK-0204-block-explicit-d1-range-entries-beyond-zone-2026-03-22_07-08-03.md |
| TASK-0205 | Block explicit D1-range entries before Avandra zone | done | high | [TASK-0165, TASK-0204] | task_manager/done/TASK-0205-block-explicit-d1-range-entries-before-zone-2026-03-22_08-04-41.md |
| TASK-0206 | Block before-zone entry-ready D1-range probe path | done | high | [TASK-0165, TASK-0205] | task_manager/done/TASK-0206-block-before-zone-entry-ready-d1-range-probe-2026-03-22_09-04-58.md |
| TASK-0207 | Block exhausted explicit D1-range execution path | done | high | [TASK-0165, TASK-0206] | task_manager/done/TASK-0207-block-exhausted-explicit-d1-range-path-2026-03-22_10-05-28.md |
| TASK-0208 | Audit non-D1-range blocked candidates near execution | done | high | [TASK-0165, TASK-0207] | task_manager/done/TASK-0208-audit-non-d1-range-blocked-candidates-2026-03-22_11-05-39.md |
| TASK-0209 | Audit WAIT_H4_RANGE candidate geometry and first-touch quality | done | high | [TASK-0165, TASK-0208] | task_manager/done/TASK-0209-wait-h4-range-geometry-and-first-touch-audit-2026-03-22_12-04-38.md |
| TASK-0210 | Audit WAIT_H4_RANGE signal-bar-close outcome quality | done | high | [TASK-0165, TASK-0209] | task_manager/done/TASK-0210-audit-wait-h4-range-signal-bar-close-outcome-2026-03-22_13-04-31.md |
| TASK-0211 | Enable ASIA-only WAIT_H4_RANGE contract | done | high | [TASK-0165, TASK-0210] | task_manager/done/TASK-0211-enable-asia-only-wait-h4-range-contract-2026-03-22_14-06-33.md |
| TASK-0212 | Audit WAIT_H4_RANGE ASIA dedup collapse | done | high | [TASK-0165, TASK-0211] | task_manager/done/TASK-0212-audit-wait-h4-range-asia-dedup-collapse-2026-03-22_15-03-33.md |
| TASK-0213 | Run shock-window confirmation for WAIT_H4_RANGE ASIA contract | done | high | [TASK-0165, TASK-0211, TASK-0212] | task_manager/done/TASK-0213-run-shock-window-confirmation-for-wait-h4-range-asia-2026-03-22_16-03-01.md |
| TASK-0214 | Search broader USDJPY window for WAIT_H4_RANGE ASIA occurrences | done | high | [TASK-0165, TASK-0211, TASK-0213] | task_manager/done/TASK-0214-search-broader-usdjpy-wait-h4-range-asia-window-2026-03-22_17-03-00.md |
| TASK-0215 | Audit WAIT_H4_RANGE ASIA trade outcomes | done | high | [TASK-0165, TASK-0214] | task_manager/done/TASK-0215-audit-wait-h4-range-asia-trade-outcomes-2026-03-22_18-05-17.md |
| TASK-0216 | Summarize last 7 days of task-manager work | done | low | [] | task_manager/done/TASK-0216-summarize-last-7-days-work-2026-03-27_00-10-59.md |
| TASK-0217 | Assess full rewrite versus targeted blueprint redesign | done | high | [TASK-0165, TASK-0216] | task_manager/done/TASK-0217-assess-full-rewrite-vs-targeted-blueprint-redesign-2026-03-27_05-27-13.md |
| TASK-0218 | Audit module prompts against implementation | done | critical | [TASK-0165, TASK-0217] | task_manager/done/TASK-0218-audit-module-prompts-against-implementation-2026-03-27_05-36-39.md |
| TASK-0219 | Implement blueprint v2 fusion engine | done | critical | [TASK-0217, TASK-0218] | task_manager/done/TASK-0219-implement-blueprint-v2-fusion-engine-2026-03-27_06-31-31.md |
| TASK-0220 | Validate blueprint v2 on fixed USDJPY windows | done | critical | [TASK-0219] | task_manager/done/TASK-0220-validate-blueprint-v2-on-fixed-usdjpy-windows-2026-03-27_07-34-38.md |
| TASK-0221 | Run blueprint v2 lab scenarios one by one | done | critical | [TASK-0219, TASK-0220] | task_manager/done/TASK-0221-run-blueprint-v2-lab-scenarios-one-by-one-2026-03-27_09-46-18.md |
| TASK-0222 | Build raw module lab audit for all synthetic scenarios | done | critical | [TASK-0219, TASK-0220, TASK-0221] | task_manager/done/TASK-0222-build-raw-module-lab-audit-for-all-scenarios-2026-03-27_10-42-17.md |
| TASK-0223 | Expand raw module lab and fix confirmed module gaps | done | critical | [TASK-0222] | task_manager/done/TASK-0223-expand-raw-module-lab-and-fix-confirmed-module-gaps-2026-03-27_12-03-28.md |
| TASK-0224 | Build v2 shadow gap audit and run real window | done | critical | [TASK-0220, TASK-0223] | task_manager/done/TASK-0224-build-v2-shadow-gap-audit-and-run-real-window-2026-03-27_12-27-27.md |
| TASK-0225 | Fix v2 D1-range gating against real shadow gap | done | critical | [TASK-0224] | task_manager/done/TASK-0225-fix-v2-d1-range-gating-against-real-shadow-gap-2026-03-27_12-56-07.md |
| TASK-0226 | Tighten v2 D1-range override with phase guard | done | critical | [TASK-0224, TASK-0225] | task_manager/done/TASK-0226-tighten-v2-d1-range-override-with-phase-guard-2026-03-27_13-18-40.md |
| TASK-0227 | Diagnose backtest runtime bottleneck versus hardware limit | done | high | [TASK-0226] | task_manager/done/TASK-0227-diagnose-backtest-runtime-bottleneck-vs-hardware-limit-2026-03-27_13-36-20.md |
| TASK-0228 | Create fast v2 active profile and reduce runtime telemetry overhead | done | critical | [TASK-0227] | task_manager/done/TASK-0228-create-fast-v2-active-profile-and-reduce-runtime-telemetry-overhead-2026-03-27_13-50-10.md |
| TASK-0229 | Identify current bot strategy and explain smart money | done | low | [] | task_manager/done/TASK-0229-identify-current-strategy-and-explain-smart-money-2026-03-27_13-58-17.md |
| TASK-0230 | Continue v2 gap reduction and assess edge state | done | critical | [TASK-0226, TASK-0228] | task_manager/done/TASK-0230-continue-v2-gap-reduction-and-assess-edge-state-2026-03-27_14-15-00.md |
| TASK-0231 | Review bot strategy and technical health | done | high | [] | task_manager/done/TASK-0231-review-bot-strategy-and-technical-health-2026-03-27_14-25-20.md |
| TASK-0232 | Audit zero-win v2 trades and find major bugs | done | critical | [TASK-0230] | task_manager/done/TASK-0232-audit-zero-win-v2-trades-and-find-major-bugs-2026-03-27_14-51-45.md |
| TASK-0234 | Remove redundant TASK-0233 and enforce final report rule | done | high | [TASK-0231] | task_manager/done/TASK-0234-remove-redundant-task-0233-and-enforce-final-report-rule-2026-03-27_15-03-57.md |
| TASK-0235 | Audit four-module opportunity visibility and coordinator misses | done | critical | [TASK-0232] | task_manager/done/TASK-0235-audit-four-module-opportunity-visibility-and-coordinator-misses-2026-03-27_15-25-10.md |
| TASK-0236 | Explain session impact in current strategy | done | low | [] | task_manager/done/TASK-0236-explain-session-impact-in-current-strategy-2026-03-27_15-52-36.md |
| TASK-0237 | Repair Wall Hunter stale direction and quantify missed clusters | done | critical | [TASK-0235] | task_manager/done/TASK-0237-repair-wall-hunter-stale-direction-and-quantify-missed-clusters-2026-03-27_16-10-27.md |
| TASK-0238 | Explain Asia liquidity core | done | low | [] | task_manager/done/TASK-0238-explain-asia-liquidity-core-2026-03-27_16-10-49.md |
| TASK-0239 | Audit surviving setups and missed opportunity causes | done | critical | [TASK-0237] | task_manager/done/TASK-0239-audit-surviving-setups-and-missed-opportunity-causes-2026-03-27_16-35-42.md |
| TASK-0240 | Root-cause audit of opportunity clusters and three losses | done | critical | [TASK-0237, TASK-0239] | task_manager/done/TASK-0240-root-cause-audit-of-opportunity-clusters-and-three-losses-2026-03-27_17-20-32.md |
| TASK-0241 | Calibrate USDJPY module paths starting with wall target semantics | done | critical | [TASK-0240] | task_manager/done/TASK-0241-calibrate-usdjpy-module-paths-starting-with-wall-target-semantics-2026-03-27_18-00-38.md |
| TASK-0242 | Fix Ghost coherence hierarchy for USDJPY calibration | done | critical | [TASK-0241] | task_manager/done/TASK-0242-fix-ghost-coherence-hierarchy-for-usdjpy-calibration-2026-03-27_18-20-00.md |
| TASK-0243 | Walk through full bot path from data to execution | todo | high | [TASK-0219, TASK-0242] | task_manager/todo/TASK-0243-walk-through-full-bot-path-from-data-to-execution-2026-03-27_19-05-00.md |
| TASK-0244 | Enforce strong four-module confirmation contract in v2 | done | critical | [TASK-0242] | task_manager/done/TASK-0244-enforce-strong-four-module-confirmation-contract-in-v2-2026-03-28_07-55-00.md |
| TASK-0245 | Audit Wall strong-path collapse and ITEE uncertainty on USDJPY clusters | done | critical | [TASK-0244] | task_manager/done/TASK-0245-audit-wall-strong-path-collapse-and-itee-uncertainty-on-usdjpy-clusters-2026-03-28_05-44-30.md |
| TASK-0246 | Audit trade management on first strong USDJPY cluster | done | critical | [TASK-0245] | task_manager/done/TASK-0246-audit-trade-management-on-first-strong-usdjpy-cluster-2026-03-28_06-07-41.md |
| TASK-0247 | Audit strong cluster stall TP source and entry-fill drift | done | critical | [TASK-0245, TASK-0246] | task_manager/done/TASK-0247-audit-strong-cluster-stall-tp-source-and-entry-fill-drift-2026-03-28_06-44-50.md |
| TASK-0248 | Explain why first strong USDJPY cluster did not win | done | critical | [TASK-0245, TASK-0246, TASK-0247] | task_manager/done/TASK-0248-explain-why-first-strong-usdjpy-cluster-did-not-win-2026-03-28_06-55-00.md |
| TASK-0249 | Quantify best RR per USDJPY opportunity cluster | done | critical | [TASK-0245, TASK-0247, TASK-0248] | task_manager/done/TASK-0249-quantify-best-rr-per-usdjpy-opportunity-cluster-2026-03-28_07-52-45.md |
| TASK-0250 | Explain four-module inputs outputs and candle requirements | done | medium | [] | task_manager/done/TASK-0250-explain-four-module-io-and-candle-requirements-2026-03-28_08-01-26.md |
| TASK-0251 | Audit raw USDJPY opportunity count versus bot coverage | done | critical | [TASK-0245, TASK-0246, TASK-0248, TASK-0249] | task_manager/done/TASK-0251-audit-raw-usdjpy-opportunity-count-vs-bot-coverage-2026-03-28_09-26-53.md |
| TASK-0252 | Clarify raw cluster metric and estimate logical trades | done | high | [TASK-0251] | task_manager/done/TASK-0252-clarify-raw-cluster-metric-and-estimate-logical-trades-2026-03-28_09-50-12.md |
| TASK-0253 | Trace logical USDJPY windows to module misses | done | critical | [TASK-0251, TASK-0252] | task_manager/done/TASK-0253-trace-logical-usdjpy-windows-to-module-misses-2026-03-28_10-09-41.md |
| TASK-0254 | Rank root-cause hypotheses for USDJPY collapse | done | critical | [TASK-0245, TASK-0251, TASK-0252, TASK-0253] | task_manager/done/TASK-0254-rank-root-cause-hypotheses-for-usdjpy-collapse-2026-03-28_10-44-27.md |
| TASK-0255 | Persist root-cause view and open three missed windows | done | critical | [TASK-0254] | task_manager/done/TASK-0255-persist-root-cause-view-and-open-three-missed-windows-2026-03-28_11-01-18.md |
| TASK-0256 | Find direction inversion root cause in ITEE and Avandra | done | critical | [TASK-0255] | task_manager/done/TASK-0256-find-direction-inversion-root-cause-in-itee-and-avandra-2026-03-28_11-18-00.md |
| TASK-0257 | Evaluate root fix versus better redesign for ITEE and Avandra | done | high | [TASK-0256] | task_manager/done/TASK-0257-evaluate-root-fix-vs-better-redesign-for-itee-avandra-2026-03-28_11-36-17.md |
| TASK-0258 | Measure ITEE direction accuracy on logical windows | done | critical | [TASK-0253, TASK-0256, TASK-0257] | task_manager/done/TASK-0258-measure-itee-direction-accuracy-on-logical-windows-2026-03-28_12-06-16.md |
| TASK-0259 | Redesign direction ownership between ITEE and Avandra | done | critical | [TASK-0256, TASK-0257, TASK-0258] | task_manager/done/TASK-0259-redesign-direction-ownership-between-itee-and-avandra-2026-03-28_12-10-43.md |
| TASK-0260 | Calibrate ITEE direction against raw USDJPY windows | done | critical | [TASK-0253, TASK-0256, TASK-0258, TASK-0259] | task_manager/done/TASK-0260-calibrate-itee-direction-against-raw-usdjpy-windows-2026-03-29_08-18-01.md |
| TASK-0261 | Rebuild Avandra trigger and D1-range contract against raw USDJPY windows | done | critical | [TASK-0253, TASK-0256, TASK-0259, TASK-0260] | task_manager/done/TASK-0261-rebuild-avandra-trigger-and-d1-range-contract-against-raw-usdjpy-windows-2026-03-29_08-53-00.md |
| TASK-0262 | Resolve ITEE wait states side-unresolved and Wall conflicts on USDJPY | done | critical | [TASK-0253, TASK-0255, TASK-0256, TASK-0260, TASK-0261] | task_manager/done/TASK-0262-resolve-itee-wait-states-side-unresolved-and-wall-conflicts-on-usdjpy-2026-03-29_10-20-00.md |
| TASK-0263 | Resolve remaining wait no-trigger and Asia bottlenecks on USDJPY | done | critical | [TASK-0253, TASK-0260, TASK-0261, TASK-0262] | task_manager/done/TASK-0263-resolve-remaining-wait-no-trigger-and-asia-bottlenecks-on-usdjpy-2026-03-29_13-20-00.md |
| TASK-0264 | Extract detailed ledger for 36 USDJPY trades | done | high | [TASK-0263] | task_manager/done/TASK-0264-extract-detailed-ledger-for-36-usdjpy-trades-2026-03-29_15-05-00.md |
| TASK-0265 | Fix Avandra no-trigger and D1-range residual bottlenecks | done | critical | [TASK-0263] | task_manager/done/TASK-0265-fix-avandra-no-trigger-and-d1-range-residual-bottlenecks-2026-03-29_15-30-00.md |
| TASK-0266 | Root-cause audit low setup quality on USDJPY | done | critical | [TASK-0253, TASK-0263, TASK-0265] | task_manager/done/TASK-0266-root-cause-audit-low-setup-quality-on-usdjpy-2026-03-29_20-45-00.md |
| TASK-0267 | Create code-only offline copy | done | medium | [] | task_manager/done/TASK-0267-create-code-only-offline-copy-2026-04-20_02-41-38.md |
| TASK-0268 | Write deep ITEE module documentation and confidence guide | done | medium | [TASK-0256, TASK-0258, TASK-0260] | task_manager/done/TASK-0268-write-deep-itee-module-documentation-and-confidence-guide-2026-04-20_20-09-02.md |
| TASK-0269 | Write deep docs for Avandra Ghost and Wall | done | medium | [TASK-0242, TASK-0245, TASK-0261, TASK-0265, TASK-0268] | task_manager/done/TASK-0269-write-deep-docs-for-avandra-ghost-and-wall-2026-04-21_02-01-18.md |
| TASK-0270 | Design the best hybrid tick-data utilization system for precise entry and low-drawdown open-trade management | todo | critical | [TASK-0189, TASK-0190, TASK-0246, TASK-0247, TASK-0268, TASK-0269] | task_manager/todo/TASK-0270-best-tick-data-utilization-system-2026-04-26_15-02-21.md |
| TASK-0271 | Design and implement a low-drawdown exit architecture with early profit lock, structural trailing, and hypothesis-failure exits | todo | critical | [TASK-0104, TASK-0185, TASK-0186, TASK-0246, TASK-0247, TASK-0270] | task_manager/todo/TASK-0271-low-drawdown-exit-architecture-2026-04-26_15-09-25.md |
| TASK-0272 | Activate demo bot on 20 symbols and persist full MetaTrader trade history to csv | done | critical | [TASK-0270, TASK-0271] | task_manager/done/TASK-0272-activate-demo-20-symbols-and-export-mt5-history-2026-04-26_15-15-00.md |
| TASK-0273 | Deep project scan advantages and development plan | done | medium | [] | task_manager/done/TASK-0273-deep-project-scan-advantages-development-plan-2026-05-22_14-30-00.md |
| TASK-0275 | Level 0 disk cleanup on cursor branch | done | high | [] | task_manager/done/TASK-0275-level0-disk-cleanup-2026-06-03_12-00-00.md |
| TASK-0276 | Level 1 config and legacy docs archive | done | high | [TASK-0275] | task_manager/done/TASK-0276-level1-config-and-docs-archive-2026-06-03_12-30-00.md |

Last Updated: 2026-06-03 14:30:00

| TASK-0277 | Close stale in_progress and obsolete todo tasks | done | medium | [TASK-0276] | task_manager/done/TASK-0277-close-stale-open-tasks-2026-06-03_18-35-00.md |
| TASK-0278 | Level 2 repo structure cleanup | done | medium | [TASK-0277] | task_manager/done/TASK-0278-level2-repo-structure-cleanup-2026-06-04_05-40-00.md |
| TASK-0279 | Remove blueprint v1, keep v2 only | done | critical | [TASK-0278] | task_manager/done/TASK-0279-remove-blueprint-v1-keep-v2-only-2026-06-03_22-53-41.md |
| TASK-0280 | Merge v2 package; remove signal/analytic layers | done | critical | [TASK-0279] | task_manager/done/TASK-0280-merge-v2-package-remove-legacy-layers-2026-06-03_23-15-00.md |
| TASK-0281 | Final cleanup audit and structure tests | done | high | [TASK-0280] | task_manager/done/TASK-0281-final-cleanup-audit-and-structure-tests-2026-06-04_00-30-00.md |
| TASK-0282 | Phase 4 gitignore, docs, archive dead modules | done | high | [TASK-0281] | task_manager/done/TASK-0282-phase4-cleanup-gitignore-docs-dead-modules-2026-06-04_01-00-00.md |
| TASK-0283 | Backtest engine split (broker/loader) + fusion test rename | done | high | [TASK-0282] | task_manager/done/TASK-0283-backtest-engine-split-phase4-5-2026-06-04_12-39-35.md |
| TASK-0284 | Extract backtest bar simulation loop to bar_loop.py | done | high | [TASK-0283] | task_manager/done/TASK-0284-extract-backtest-bar-loop-2026-06-04_20-45-00.md |
| TASK-0285 | Complete architecture plan remainder (reporting, docs, fixes) | done | high | [TASK-0284] | task_manager/done/TASK-0285-complete-architecture-plan-remainder-2026-06-04_21-10-00.md |
| TASK-0286 | ITEE bug fix audit and repair (B1–B6, M1–M8) | done | critical | [TASK-0285] | task_manager/done/TASK-0286-itee-bugfix-audit-and-repair-2026-06-03_12-00-00.md |
