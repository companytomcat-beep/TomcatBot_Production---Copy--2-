# TASK-0115

- ID: TASK-0115
- Title: Blueprint funnel diagnosis and controlled gating tune
- Status: done
- Priority: high
- Dependencies: [TASK-0111, TASK-0113]
- Created At: 2026-03-12 10:44:29
- Updated At: 2026-03-13 02:47:00

## Summary
- Current funnel drops a large share of setups before execution.
- Main reject reasons include STATE_NOT_EXECUTE_READY and D1_RANGE.
- Goal: improve accepted->executed throughput with controlled, measurable tuning.

## Done Criteria
- [x] Produce per-symbol funnel report: detected -> accepted -> scheduled -> executed -> outcomes.
- [x] Add runbook mapping top reject reasons to exact config knobs.
- [x] Create at least two controlled tuning profiles and compare on identical windows.
- [x] Increase execution throughput vs baseline without material PF degradation.

## Progress Notes
- Added runtime symbol-level funnel counters in backtest stats and report.
- Added `tools/blueprint_funnel_report.py` for CSV + reject-reason runbook generation.
- Built and compared:
  - `config/profiles/blueprint_tune_control.yaml`
  - `config/profiles/blueprint_tune_relaxed_state.yaml`
- On 3-day same-window comparison:
  - acceptance improved (`23 -> 24`)
  - execution throughput unchanged (`6 -> 6`)
  - quality improved (`PF 1.78 -> 1.99`)
- Added duplicate/open-skip reason histograms to isolate throughput bottleneck.
- Added controlled scale-in profiles:
  - `config/profiles/blueprint_tune_scalein2.yaml`
  - `config/profiles/blueprint_tune_scalein2_balanced.yaml`
  - `config/profiles/blueprint_tune_scalein2_loose.yaml`
  - `config/profiles/blueprint_tune_scalein2_open8.yaml`
- Latest 1-day control vs scale-in-open:
  - executed trades increased (`4 -> 8`)
  - but net profit degraded materially (`-11.75 -> -22.28`)
  - criterion "throughput up without material degradation" still not satisfied.
- Final 3-day control vs scale-in-profit:
  - `executed`: `6 -> 7`
  - `scheduled`: `6 -> 8`
  - `PF`: `0.929 -> 2.384`
  - `win_rate`: `16.67% -> 28.57%`
  - `net_profit`: `-0.87 -> +16.99`
  - criterion satisfied.

## Output / Changed Files
- tools/blueprint_funnel_report.py
- config/profiles/blueprint_tune_*.yaml
- docs/blueprint_funnel_optimization.md
- runtime/reports/blueprint_funnel_*.csv

## Execution Notes
- Follow single-variable iteration discipline.


