# TASK-0116

- ID: TASK-0116
- Title: Build statistical validation pack for real-money readiness
- Status: done
- Priority: high
- Dependencies: [TASK-0112, TASK-0115]
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-13 04:43:19

## Summary
- Current sample size and window coverage are insufficient for real-money deployment.
- Goal: standardized multi-window validation protocol with objective pass/fail gates.

## Done Criteria
- [x] Implement validation pack for 7/14/30-day windows plus OOS and walk-forward.
- [x] Version gate thresholds for PF, win rate, trades, drawdown, expectancy.
- [x] Auto-generate baseline vs candidate comparison report.
- [x] Decision output GO/NO_GO is reproducible across reruns.

## Progress Notes
- Implemented `tools/run_validation_pack.py` with deterministic decision logic and output artifacts (`summary.csv`, `decision.json`, `report.md`).
- Added gate config versioning fields in:
  - `config/profiles/release_gate.yaml` (`version: 2`)
  - `config/profiles/oos_gate.yaml` (`version: 2`)
- Added protocol documentation in `docs/real_money_validation_protocol.md`.
- Executed full 7/14/30 validation pack on:
  - baseline: `config/profiles/blueprint_tune_control.yaml`
  - candidate: `config/profiles/blueprint_tune_scalein2_profit.yaml`
  - symbols: `EURUSD,GBPUSD,USDJPY`
- Generated reports:
  - `runtime/reports/task0116_validation_v1_summary.csv`
  - `runtime/reports/task0116_validation_v1_decision.json`
  - `runtime/reports/task0116_validation_v1_report.md`
- Reproducible decision observed: `NO_GO`.

## Output / Changed Files
- config/profiles/release_gate.yaml
- config/profiles/oos_gate.yaml
- tools/run_validation_pack.py
- docs/real_money_validation_protocol.md

## Execution Notes
- Focus on statistical proof quality, not one-off runs.
