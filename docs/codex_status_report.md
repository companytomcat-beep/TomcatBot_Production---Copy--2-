# Codex Status Report (Phase 0)

## 1) Timeframe Selection (Live / Dry / Backtest)

**Live main pipeline**
- `main.py:178` — `engine_obj.fetch_symbol_data(symbol, 'H4')`
- `main.py:181` — fallback CSV path `data_history/{symbol}_H4.csv`
- `main.py:198` — freshness check assumes H4 cadence (`240 minutes`)
- `main.py:399` — `engine_obj.fetch_symbol_data(symbol, 'H4')` in trade management

**Dry-run pipeline**
- `main_dry_run_pipeline.py:20` — `load_df_for_symbol(..., timeframe='H4')`
- `main_dry_run_pipeline.py:23` — `engine.fetch_symbol_data(symbol, timeframe)`
- `main_dry_run_pipeline.py:69` — `timeframe='H4'` passed explicitly

**Backtest runner**
- `backtest/run_backtest.py:9` — CLI usage example `--timeframe H4`
- `backtest/run_backtest.py:1144` — `--timeframe` arg default `H4`

## 2) Direction Support (BUY/SELL end-to-end?)

**Signals**
- `signal_layers/signal_generator.py` defines `Signal.direction` but **only creates BUY signals**:
  - `signal_layers/signal_generator.py:72` — “Logic (BUY candidate)”
  - `signal_layers/signal_generator.py:121` — requires bullish structure
  - `signal_layers/signal_generator.py:280-286, 346-348` — appends `direction='buy'`

**Execution (Live)**
- `main.py:234` — action derived from `sig.direction` (BUY if startswith `b`, else SELL)

**Execution (Backtest)**
- `backtest/run_backtest.py:982` — side derived from `sig.direction` (BUY if startswith `b`, else SELL)

**Trade management**
- `execution_layer/trade_guardian.py:137-168` — explicit SELL management logic (BE/trailing/partial)

**Conclusion:** SELL is supported in execution + management, but **signal generation is BUY-only**, so SELL trades will not be produced in practice.

## 3) Skip Counters: Where and Why

**Counters incremented in backtest**
- `backtest/run_backtest.py:887` — `orders_skipped_invalid_levels` when BUY has `sl >= open_price`
- `backtest/run_backtest.py:893` — `orders_skipped_invalid_levels` when SELL has `sl <= open_price`
- `backtest/run_backtest.py:902` — `orders_skipped_risk_calc` when volume is `None` or `<= 0`

**Risk calc failure sources (compute_lot_size_top)**
- `execution_layer/risk_manager.py` has multiple early-returns leading to `None`, including:
  - missing/invalid `tick_value` or `tick_size` (`risk_manager.py:80-136`)
  - invalid `risk_distance_price` (zero/negative) (`risk_manager.py:131-148`)
  - raw volume <= 0 (`risk_manager.py:163-165`)
  - volume step rounding to zero (`risk_manager.py:171-175`, `risk_manager.py:195-198`)
  - balance / equity fetch failures or invalid inputs (multiple `return None` across file)

## 4) Table: Top 5 Likely Skip Causes (inferred from code)

| Rank | Skip Counter | Likely Cause | Evidence (path:line) |
|---:|---|---|---|
| 1 | invalid_levels | BUY: `sl >= open_price` | `backtest/run_backtest.py:887` |
| 2 | invalid_levels | SELL: `sl <= open_price` | `backtest/run_backtest.py:893` |
| 3 | risk_calc | Tick value/size missing or zero | `execution_layer/risk_manager.py:80-136` |
| 4 | risk_calc | SL distance zero/invalid (risk_distance <= 0) | `execution_layer/risk_manager.py:131-148` |
| 5 | risk_calc | Volume rounding/flooring to zero due to step/min | `execution_layer/risk_manager.py:171-175`, `execution_layer/risk_manager.py:195-198` |

---

Phase 0 complete: no behavior changes made.
