# Execution Physics Bug Report

## SECTION 1 - Key Metrics Summary
Data source:
- `backtest/output/20260218_104136/trade_execution_audit.csv`
- `docs/trade_execution_audit_summary.md`

Observed metrics (executed trades only, `n=11`):
- mean `sl_distance_pips`: `31.5909`
- median `sl_distance_pips`: `24.1000`
- min `sl_distance_pips`: `9.0000`
- mean `tp_distance_pips`: `63.1636`
- mean `spread_at_entry`: `0.0002036` (price units)
- mean `rr_ratio`: `2.0`
- `% spread >= 30% of SL distance`: `0.00%`
- `% sl_distance < spread * 2`: `0.00%`
- `% tp_distance < sl_distance`: `0.00%`
- `% fill_price_open != signal_entry`: `90.91%`
- `% post_fill_reanchor_applied`: `90.91%`

Interpretation:
- SL/TP side placement at execution time is mostly consistent with entry geometry.
- Spread is not dominating SL distance in this sample.
- Fill/slippage mismatch is very frequent and re-anchoring is active on almost all executed trades.

## SECTION 2 - Critical Findings
1. **High fill mismatch frequency**: `90.91%` of trades fill at a different price than signal entry.  
   This forces post-fill re-anchoring almost always, so any anchoring inconsistency becomes high-impact.
2. **Backtest bar model is SL-first on same-bar SL/TP collision** in `backtest/run_backtest.py:450` and `backtest/run_backtest.py:451`.  
   In volatile bars this pessimistic rule can inflate SL exits and worsen expectancy.
3. **Expectancy remains strongly negative despite normal SL geometry**.  
   Given spread-vs-SL checks are clean in this sample, repeated SL hits are more likely from entry quality/timing plus bar-level fill assumptions than from raw SL being too close to spread.

## SECTION 3 - Anchoring Consistency Issues
Potentially sensitive locations where computations still start from signal-side values before actual fill:
- `main.py:738` level validation uses `entry_val` (signal entry pre-fill).
- `main.py:782` risk distance converted from signal-side entry/sl pre-fill.
- `main.py:817` position sizing consumes pre-fill SL distance.
- `backtest/run_backtest.py:2077` scheduling uses `sig_entry`.
- `backtest/run_backtest.py:2086` RR computed from `sig_entry/sig_sl/sig_tp` before fill.
- `backtest/run_backtest.py:1431` and `backtest/run_backtest.py:1434` fallback TP recompute when re-anchor is unavailable, using signal-derived SL with fill price.
- `core/data_engine.py:50` and `core/data_engine.py:61` verification compares broker SL/TP against requested SL/TP values (can disagree after valid post-fill correction flows).

Notes:
- Post-fill side validation is present and correct in `main.py:1062` and `backtest/run_backtest.py:1492`.
- Trade management resolves canonical entry via `entry_price/fill_price_open` in `execution_layer/trade_guardian.py:98`.

## SECTION 4 - Pip/Point Conversion Issues
Audit findings around unit conversion:
- `core/order_validation.py:64` uses FX-only `pip_size_for_symbol`; non-FX symbols have no native pip mapping.
- `backtest/run_backtest.py:1657` converts to "pips" via FX pip size else falls back to `point` (for metals/indices this is effectively points, not true pips).
- `core/position_sizing.py:81` expects `sl_distance` in ticks; callers convert with `risk_dist/tick_size`.
- `backtest/run_backtest.py:1583` and `main.py:782` fallback to raw price distance when `tick_size` missing, which can break unit consistency if `tick_value` is still per-tick.
- `execution_layer/risk_manager.py:140` has similar fallback (`abs_distance * tick_val`) that may mis-estimate loss-per-lot when `tick_size` is unavailable.

## SECTION 5 - Most Likely Root Cause (with reasoning)
Most likely root cause is **not primary SL placement width**.  
Primary issue appears to be a combination of:
1) **fill/entry drift is frequent**, so execution depends heavily on re-anchoring correctness every cycle; and  
2) **backtest execution physics are pessimistic on same-bar hit resolution** (`SL-first`), which can overcount SL outcomes and push expectancy negative.

This points to the **execution simulation layer (backtest engine assumptions + anchoring dependency)** as the dominant source of observed repeated SL outcomes in current audit, more than spread-vs-SL geometry itself.

## SECTION 6 - Top 5 Fix Candidates (proposal only)
1. Add configurable same-bar resolution policy in backtest (`SL_FIRST`, `TP_FIRST`, `MID_PRICE`, `NEXT_TICK`) and compare sensitivity.
2. Make post-fill canonicalization stricter: a single canonical `entry_price=fill_price_open` source for all RR/risk persistence fields immediately after fill.
3. Persist per-trade `risk_amount_expected_vs_actual` to main trade ledger (`backtest_trades.csv`) for drift monitoring over time.
4. Normalize audit/report terminology for non-FX: expose both `distance_points` and `distance_pips_fx` to avoid mixed-unit interpretation.
5. Add hard invariant checks in runtime/backtest: reject/flag any trade where post-fill SL/TP side is corrected more than once or where unit prerequisites (`tick_size`, `tick_value`) are incomplete.
