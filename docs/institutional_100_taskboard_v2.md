# Institutional 100% Taskboard v2

Goal: move the bot to stable institutional-grade behavior with predictable execution, controlled risk, and coherent feature interactions.

## Success Criteria
- Stable profit factor across multiple windows/symbols.
- Positive expectancy with enough trade count.
- Controlled drawdown.
- Reliable execution path (levels, sizing, post-fill checks).
- Low feature conflict (gates do not over-block each other).

---

## Track A - Critical
- `I100-A001` Signal bottleneck audit with runtime counters/histograms - `DONE`
- `I100-A002` Add missing signal-layer switches for strictness control - `DONE`
- `I100-A003` Preserve backward behavior with safe defaults - `DONE`
- `I100-A004` Auto-report feature activation ratio from real config - `DONE`
- `I100-A005` Backtest A/B profile consistency (config-path driven runs) - `DONE`

## Track B - Full Review
- `I100-B001` Signal pipeline order/dependency review - `DONE`
- `I100-B002` BUY/SELL symmetry review - `DONE`
- `I100-B003` MTF causal/incremental safety review - `DONE`
- `I100-B004` Post-fill anchoring and execution integrity review - `DONE`
- `I100-B005` Backtest realism review (collision/spread/gap/bid-ask) - `DONE`

## Track C - Feature Utilization
- `I100-C001` Extract enabled/disabled ratio from current config - `DONE`
- `I100-C002` Generate activation + pressure report - `DONE`
- `I100-C003` Define operational profiles (strict/balanced/aggressive) - `DONE`
- `I100-C004` Define safe migration + rollback rules - `DONE`

## Track D - Switch Coverage
- `I100-D001` Find unswitched features and feasibility map - `DONE`
- `I100-D002` Add `time_filter_enabled` switch - `DONE`
- `I100-D003` Add scoring switches for volume/displacement/divergence - `DONE`
- `I100-D004` Add scoring switches for inducement/fvg/context - `DONE`
- `I100-D005` Add `sweep_freshness_enforced` switch - `DONE`
- `I100-D006` Expose new switches in diagnostics snapshot - `DONE`

## Track E - Cohesion
- `I100-E001` Reduce gate conflicts via config-driven controls - `DONE`
- `I100-E002` Reduce stale-sweep false blocks via direct switch - `DONE`
- `I100-E003` Decouple context gate from hard local-score rejection path - `DONE`
- `I100-E004` Prepare systematic tuning path without default behavior break - `DONE`
- `I100-E005` Create layered regression checklist for each batch - `DONE`

---

## Batch Execution Log

### Batch 1 - Completed
- IDs: `I100-A001`, `I100-D001..D006`, `I100-C001..C002`
- Outputs:
  - `docs/feature_catalog_detailed.md`
  - `docs/feature_activation_report.md`
  - `tools/generate_feature_activation_report.py`
  - Added switches in `core/config_loader.py` and `config/config.yaml`
  - Wired switches in `signal_layers/signal_generator.py`

### Batch 2 - Completed
- IDs: `I100-A005`, `I100-E001`, `I100-E004`
- Outputs:
  - Backtest config-path support for clean A/B runs in `backtest/run_backtest.py`
  - Reduced gate conflicts with switchable freshness/context/scoring components

### Batch 3 - Completed
- IDs: `I100-C003`, `I100-C004`, `I100-E005`
- Outputs:
  - `config/profiles/institutional/institutional_strict.yaml`
  - `config/profiles/institutional/institutional_balanced.yaml`
  - `config/profiles/institutional/institutional_aggressive.yaml`
  - `docs/institutional_profile_migration.md`
  - `docs/regression_layered_checklist.md`

---

## Progress Estimate
- Technical implementation: `~90%`
- Feature-cohesion stabilization: `~78%`
- Institutional readiness (final): `~76%`

Note: final readiness requires real forward validation windows; code-only completion is not enough for real-money promotion.

