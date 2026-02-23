# Institutional Upgrade Taskboard

## Goal
Reach stable institutional-grade behavior: persistent edge, bounded portfolio risk, and deterministic operations.

## Baseline
- Capability coverage: `~81%`
- Real-account readiness: `~58%` (demo/forward only, not production-ready yet)

---

## Phase A - Portfolio Risk Controls

### A-101 - Concurrent Portfolio Risk Model
- Status: `DONE`
- Delivered:
  - New shared guard: `core/portfolio_risk.py`
  - Config-driven limits:
    - `risk.portfolio_risk_enabled`
    - `risk.max_total_open_risk_pct`
    - `risk.max_symbol_open_risk_pct`
    - `risk.currency_exposure_enabled`
    - `risk.max_currency_open_risk_pct`
    - `risk.currency_exposure_allowlist`
  - Runtime reason codes:
    - `PORTFOLIO_TOTAL_RISK_LIMIT`
    - `PORTFOLIO_SYMBOL_RISK_LIMIT`
    - `PORTFOLIO_CURRENCY_RISK_LIMIT`

### A-102 - Correlation Cluster Guard
- Status: `DONE`
- Delivered:
  - Config-driven correlation groups:
    - `risk.correlation_guard_enabled`
    - `risk.correlation_max_open_per_group`
    - `risk.correlation_groups`
  - Runtime reason code:
    - `PORTFOLIO_CORRELATION_GROUP_LIMIT`

### A-103 - Tests + Smoke Validation
- Status: `DONE`
- Validation:
  - Unit tests added: `tests/test_portfolio_risk.py`
  - Full suite: `165 passed`
  - Smoke backtest:
    - `backtest/output/A101_portfolio_risk_smoke_3d`
    - `portfolio_risk_blocks=7`
    - `orders_skipped_portfolio_risk=7`
    - reason histogram present in `backtest_report.json`

---

## Phase B - Market Regime Gate

### B-201 - Define Tradeable/Non-tradeable Regimes
- Status: `DONE`
- Delivered:
  - Regime policy map in config:
    - `strategy.regime_gate_enabled`
    - `strategy.regime_allowed_directions`
  - Runtime reason-coded gate:
    - module: `core/regime_gate.py`
    - reasons: `REGIME_GATE_BLOCKED_NONE`, `REGIME_GATE_BLOCKED_DIRECTION`

### B-202 - Wire Regime Gate Before Execution
- Status: `DONE`
- Delivered:
  - Wired in:
    - `backtest/run_backtest.py`
    - `main.py`
    - `main_dry_run_pipeline.py`
  - Runtime/report counters:
    - `regime_gate_blocks`
    - `regime_gate_reasons`
    - `regime_gate_regime_counts`
    - `regime_gate_blocks_by_symbol`

### B-203 - Tests + Smoke Validation
- Status: `DONE`
- Validation:
  - Unit tests: `tests/test_regime_gate.py`
  - Full suite: `173 passed`
  - Smoke:
    - `backtest/output/B201_regime_portfolio_smoke_3d`

---

## Phase C - Liquidity-Anchored SL Quality

### C-301 - SL placement behind liquidity clusters
- Status: `DONE`
- Delivered:
  - Liquidity-anchored SL with minimum ATR floor:
    - `strategy.sl_liquidity_anchor_enabled`
    - `strategy.sl_liquidity_anchor_lookback_bars`
    - `strategy.sl_liquidity_cluster_atr_mult`
    - `strategy.sl_min_distance_atr_mult`
  - Implemented in: `signal_layers/signal_generator.py` via `_build_buy_levels` and `_build_sell_levels`

### C-302 - Realized RR quality safeguards
- Status: `DONE`
- Delivered:
  - New RR guard in centralized validation:
    - `core/order_validation.py` -> `compute_rr_ratio`, `validate_rr_floor`
  - Config:
    - `strategy.rr_quality_guard_enabled`
    - `strategy.min_rr_quality_floor`
  - Wired in:
    - `backtest/run_backtest.py`
    - `main.py`
    - `main_dry_run_pipeline.py`
  - Runtime/report counters:
    - `orders_skipped_rr_quality`
    - `rr_quality_reasons`

### C-303 - Tests + smoke validation
- Status: `DONE`
- Validation:
  - Unit tests:
    - `tests/test_sl_distance_floor.py`
    - `tests/test_rr_quality_guard.py`
  - Full suite: `173 passed`
  - Smoke:
    - `backtest/output/C303_rr_quality_smoke_3d`
    - `orders_skipped_rr_quality=0` (dataset-dependent; reporting path verified)

---

## Phase D - Real-Account Promotion Gate

### D-401 - Multi-week demo forward validation
- Status: `DONE`
- Delivered so far:
  - Promotion gate evaluator module: `core/promotion_gate.py`
  - CLI report generator: `tools/promotion_gate_report.py`
  - Output artifact: `promotion_gate.json` from backtest/forward artifacts
  - Forward-proxy run:
    - `backtest/output/D401_forward_proxy_14d`
    - `backtest/output/D401_forward_proxy_14d/promotion_gate.json`
  - Extended validation profile run:
    - `backtest/output/AB_P9_sellonly_q70_tm_28d_20260223_085359`

### D-402 - Statistical acceptance criteria
- Status: `DONE`
- Acceptance criteria implemented:
  - Profit factor >= `1.30`
  - Positive weeks >= `60%`
  - Max drawdown <= `10%`
  - Min trades >= `80`
- Validation:
  - Unit tests: `tests/test_promotion_gate.py`
  - Doc: `docs/real_account_promotion_gate.md`
  - Sample output: `backtest/output/C303_rr_quality_smoke_3d/promotion_gate.json`

### D-403 - Go/No-Go decision for real account
- Status: `DONE`
- Delivered:
  - Latest decision doc: `docs/promotion_gate_decision_latest.md`
  - Current decision: `NO_GO` (insufficient PF and trade count)

---

## Phase E - Profitability Stabilization

### E-501 - Operational profile tuning for current regime
- Status: `DONE`
- Delivered:
  - Fast sweep optimization improvements in `backtest/parameter_sweep_scoring_v2.py`
  - Selected live profile documented in `docs/profit_profile_20260223.md`
  - Config updated to tuned profile (`SELL_ONLY` regime map + time management ON)
  - Smoke validation:
    - `backtest/output/CURRENT_PROFILE_SMOKE_7d`
    - `profit_factor>1` and positive net result in smoke window

### E-502 - BUY-side diagnostics and rehabilitation
- Status: `DONE`
- Delivered:
  - Diagnostic report: `docs/buy_side_diagnostics_20260223.md`
  - Root-cause fix report: `docs/buy_side_root_cause_fix_20260223.md`
  - BUY-side rehabilitation gate (opt-in, reason-coded) in `signal_layers/signal_generator.py`:
    - `strategy.buy_rehab_enabled`
    - `strategy.buy_rehab_require_local_bullish_state`
    - `strategy.buy_rehab_require_volume_confirmation`
    - `strategy.buy_rehab_require_displacement`
    - `strategy.buy_rehab_min_displacement_ratio`
    - `strategy.buy_rehab_min_context_score`
  - Side-level report metrics wired in `backtest_report.json`:
    - `signals_generated_by_side`
    - `signals_scheduled_by_side`
    - `orders_executed_by_side`
    - `side_performance`
  - BUY-rehab observability in backtest report:
    - `buy_rehab_reject_count`
    - `buy_rehab_reasons`
  - Tests:
    - `tests/test_buy_rehab_gate.py`
    - `tests/test_backtest_buy_rehab_metrics.py`
  - Balanced profile artifact:
    - `config/profiles/tuning/e502_balanced_two_sided_rehab.yaml`
  - Validation report:
    - `docs/e502_buy_side_rehabilitation_report.md`

---

## Execution Order
1. `A-101`
2. `A-102`
3. `A-103`
4. `B-201`
5. `B-202`
6. `B-203`
7. `C-301`
8. `C-302`
9. `C-303`
10. `D-401`
11. `D-402`
12. `D-403`

---

## Current Focus
- Active task: `NONE`
- Next deliverable:
  - Institutional taskboard fully completed through `E-502`.
