# Roadmap: Real-Money Readiness to 100%

- Baseline readiness (current): **38%**
- Roadmap owner: Trading Bot Engineering
- Created At: 2026-03-12 10:44:29
- Last Updated: 2026-03-12 10:44:29

## Phase R1 - Critical Stabilization (Target: 55%)
- Scope: Remove blockers that corrupt execution quality and promotion gates.
- Tasks:
  - TASK-0111
  - TASK-0112
  - TASK-0113
- Exit Gate:
  - `pytest -q` passes with no critical failure
  - smoke backtest shows no false immediate TIME_MGMT hard-limit closures
  - gate outputs match real backtest metrics

## Phase R2 - Runtime Reliability Hardening (Target: 70%)
- Scope: Improve runtime fault transparency and operator safety.
- Tasks:
  - TASK-0114
  - TASK-0118
- Exit Gate:
  - broad exception swallowing reduced on hot paths
  - logs include full context + traceback for recoverable/critical exceptions
  - config contracts documented and validated by tests

## Phase R3 - Signal Funnel and Throughput Quality (Target: 82%)
- Scope: Improve setup-to-trade conversion without degrading signal quality.
- Tasks:
  - TASK-0115
- Exit Gate:
  - per-symbol funnel report available
  - execution throughput improves vs baseline
  - reject-reason runbook linked to tunable controls

## Phase R4 - Statistical Proof Pack (Target: 92%)
- Scope: Build sufficient statistical evidence for production promotion.
- Tasks:
  - TASK-0116
  - TASK-0117
- Exit Gate:
  - validation pack (7/14/30 day + OOS + walk-forward) reproducible
  - calibrated execution-cost profiles integrated in comparisons
  - release/oos gates pass on independent windows

## Phase R5 - Governance and Promotion Control (Target: 100%)
- Scope: Finalize objective GO/NO_GO governance for real capital.
- Tasks:
  - TASK-0119
- Exit Gate:
  - readiness scorecard auto-updates after each validation cycle
  - explicit promotion policy with evidence links
  - final GO decision backed by reproducible reports

## Continuous KPI Stack
- Profit factor
- Expectancy
- Win rate
- Maximum drawdown
- Trade count and symbol coverage
- Execution drift and post-fill correction rate
- Exception rate by location

## Operating Rule
- Do not start the next phase until current phase Exit Gate is fully passed.
- Every major change must include short-window backtest + comparison report.
