# Feature Activation Report

- Generated at: `2026-02-24T11:07:05.772427+00:00`
- Source config: `C:\Users\Administrator\Desktop\vs code projects\TomcatBot_Production - Copy (2)\config\config.yaml`

## Toggle Coverage

- Total boolean switches: `64`
- Enabled (`true`): `47`
- Disabled (`false`): `17`
- Enabled ratio: `73.44%`

## Current Disabled Switches

- `ai.dxy_bias_enabled`
- `execution.dry_run_orders`
- `execution.time_mgmt_allow_loss_exit`
- `logging.signal_detect_log_enabled`
- `strategy.buy_rehab_enabled`
- `strategy.buy_rehab_require_displacement`
- `strategy.buy_rehab_require_volume_confirmation`
- `strategy.confirm_tf_enabled`
- `strategy.entry_structure_confirm_enabled`
- `strategy.liquidity_context_enabled`
- `strategy.local_score_dynamic_threshold_enabled`
- `strategy.news_filter_enabled`
- `strategy.scoring_v2_shadow_mode`
- `strategy.scoring_v2_sticky_winner_enabled`
- `trading_sessions.asia`
- `trading_sessions.ignore_time_filters`
- `trading_sessions.new_york`

## Recent Runtime Pressure (last 4 days of reports)

- Reports scanned: `182`
- signals_generated: `103986`
- orders_executed: `3323`
- execution_rate: `3.20%`
- duplicate_signal_blocks_dedup: `56896`
- orders_skipped_invalid_levels: `8275`
- orders_skipped_risk_calc: `1270`

### Top Rejection Histograms

- invalid_levels_reasons:
  - `SPREAD_TOO_HIGH`: `8275`
- sweep_candidates_rejected_reason:
  - `NO_SWEEP_AFTER_FORMATION`: `7712864`
  - `STALE_SWEEP_CANDIDATE`: `2614170`
  - `BUY_DISABLED_BY_PRE_GATE`: `152812`
  - `MAX_CANDIDATES_REACHED`: `4754`
  - `MTF_DIRECTION_PRE_GATE_FAIL`: `921`
  - `MTF_TREND_NEUTRAL_PRE_GATE`: `573`
- regime_gate_reasons:
  - `REGIME_GATE_BLOCKED_DIRECTION`: `623`
