# Scoring V2 Design

## Scope
- SC0-RANK: compute and report `Quality`, `Confidence`, `FinalRankScore` only.
- SC1-SELECT: optional rank-based selection (`top_n`, min filters).
- SC2-STABILITY: optional stability controls for market-entry selection.

Default behavior is preserved:
- If `strategy.scoring_v2_selection_enabled=false`, selection logic is bypassed and legacy flow is unchanged.

## Quality
- `quality_score_0_100` in range `0..100`.
- Built from normalized technical factors and config-driven weights:
  - `base_sweep`
  - `volume_confirmation`
  - `displacement_velocity`
  - `fvg_overlap`
  - `divergence`
  - `inducement_swept`
- Formula:
  - `quality = 100 * sum(weight_i * normalized_i)`

## Confidence
- `confidence_0_1` in range `0..1`.
- Built from transparent factors:
  - `data_completeness`
  - `spread_stability`
  - `signal_clarity`
  - `conflict_penalty`
- Formula:
  - `confidence = clamp(average(factors), 0, 1)`

## Final Rank
- `final_rank_score_0_100 = quality_score_0_100 * confidence_0_1`
- Used for ranking candidates.

## SC1 Selection (Opt-in)
- Enabled only when `scoring_v2_selection_enabled=true`.
- Min filters (only when enabled):
  - `scoring_v2_min_quality`
  - `scoring_v2_min_confidence`
  - `scoring_v2_min_rank_score`
- Ranking:
  - primary: `final_rank_score_0_100` (desc)
  - tie-breaker: `scoring_v2_tiebreaker` (`QUALITY` or `CONFIDENCE`)
- Scope:
  - `scoring_v2_selection_scope` = `PER_SYMBOL` or `GLOBAL`
- Cap:
  - `scoring_v2_top_n_per_cycle`

## SC2 Stability (Opt-in, only when selection is enabled)
- `scoring_v2_window_mode`:
  - `NONE`: no window lock.
  - `FIXED`: selection is stabilized inside fixed windows.
- `scoring_v2_window_bars`:
  - number of entry bars per fixed window.
- `scoring_v2_sticky_winner_enabled`:
  - keep previous winner for a short horizon.
- `scoring_v2_sticky_winner_bars`:
  - sticky holding duration.
- `scoring_v2_min_rank_margin`:
  - minimum score gap required between rank1 and rank2.
  - if gap is smaller, trade is dropped with `V2_DROP_INSUFFICIENT_MARGIN`.
- `scoring_v2_max_selected_per_symbol_per_window`:
  - hard cap of selected signals per symbol in a fixed window.

### Simple numeric example
- Candidate A: `final_rank=72`
- Candidate B: `final_rank=69`
- `min_rank_margin=5`
- Gap is `3`, so no trade is selected in that group.

If sticky winner is active:
- Previous winner score `70`, new top score `73`, margin `5`
- Improvement is `3 < 5`, previous winner remains selected.

## Output and Observability
- `scoring_v2.csv` columns include:
  - `quality`, `confidence`, `final_rank_score`, `rank_position`
  - `selected`, `drop_reason`
  - `selection_decision_reason`
  - `selection_scope`, `top_n`
  - `main_reason`

Reason codes include:
- `V2_DROP_MIN_QUALITY`
- `V2_DROP_MIN_CONFIDENCE`
- `V2_DROP_MIN_RANK`
- `V2_DROP_LOW_RANK`
- `V2_DROP_INSUFFICIENT_MARGIN`
- `V2_DROP_STICKY_WINNER_ACTIVE`
- `V2_DROP_WINDOW_FIXED`
- `V2_DROP_WINDOW_LIMIT`

## SC3 Production Switch (Safe Live Activation)
- `scoring_v2_production_enabled`:
  - when `true`, V2 selection can affect executable signals.
- `scoring_v2_shadow_mode`:
  - V2 is computed and monitored, but execution remains legacy.
- `scoring_v2_fallback_on_error`:
  - when V2 processing fails, fallback to legacy signals (default `true`).
- `scoring_v2_kill_switch_enabled` + `scoring_v2_kill_switch_error_limit`:
  - repeated V2 errors trigger runtime kill switch; V2 is disabled effectively.
  - config file is not mutated; disable happens in runtime state only.
- `scoring_v2_monitoring_enabled`:
  - emits per-cycle monitoring rows for analysis.

### Safe rollout order for live
1. Start with `shadow_mode=true`, `production_enabled=false`.
2. Observe `scoring_v2_monitoring.csv` and `scoring_v2.csv` (`shadow_selected`).
3. If stable (no repeated fallback / kill switch), set `production_enabled=true`.

### Monitoring outputs
- `backtest/output/<run_id>/scoring_v2_monitoring.csv`
  - `timestamp,total_candidates,legacy_accept_count,v2_selected_count,shadow_mode,production_enabled_effective,fallback_triggered,v2_error_count`
- `scoring_v2.csv` adds:
  - `shadow_selected` (true/false, meaningful when shadow mode is active)
