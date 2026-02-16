# Pre-Demo Readiness Report

## Status

All 12 pre-demo scan issues are now **FIXED** in codebase scope.

## Checklist (12/12 FIXED)

1. `#1` Active-trades race safety: **FIXED**  
   References:
   - `main.py:59`
   - `main.py:69`
   - `main.py:91`
   - `tests/test_active_trades_thread_safety.py:1`

2. `#2` Forced exit removal / graceful shutdown: **FIXED**  
   References:
   - `core/orchestrator.py:189`
   - `core/orchestrator.py:202`
   - `core/startup_manager.py:248`
   - `core/async_runtime.py:198`

3. `#3` News filter hot-path network dependency: **FIXED**  
   References:
   - `core/economic_calendar.py:19`
   - `core/economic_calendar.py:193`
   - `core/economic_calendar.py:251`
   - `backtest/run_backtest.py:1415`

4. `#4` Trade management timeframe on scan TF instead of entry TF: **FIXED**  
   References:
   - `main.py:156`
   - `main.py:848`
   - `main.py:908`
   - `tests/test_management_timeframe.py:14`

5. `#5` MTF fetched bars insufficient for structural lookback: **FIXED**  
   References:
   - `core/mtf_utils.py:52`
   - `core/mtf_utils.py:878`
   - `core/mtf_utils.py:928`
   - `tests/test_mtf_required_bars.py:61`

6. `#6` State persistence thread safety / DB lock handling: **FIXED**  
   References:
   - `core/state_manager.py:35`
   - `core/state_manager.py:49`
   - `core/state_manager.py:98`

7. `#7` SELL implicitly tied to MTF: **FIXED**  
   References:
   - `signal_layers/signal_generator.py:152`
   - `main.py:1210`
   - `config/config.yaml:43`
   - `tests/test_sell_flag_explicit.py:90`

8. `#8` Spread gate absolute/global (not per-symbol comparable): **FIXED**  
   References:
   - `core/order_validation.py:69`
   - `core/order_validation.py:105`
   - `main.py:550`
   - `backtest/run_backtest.py:1225`
   - `tests/test_spread_normalization.py:16`

9. `#9` DXY bias too limited: **FIXED**  
   References:
   - `ai_engine/context_processor.py:148`
   - `ai_engine/scoring_matrix.py:54`
   - `backtest/run_backtest.py:950`
   - `tests/test_dxy_bias_mapping.py:41`

10. `#10` Artificial liquidity fallback (1.01x/0.99x) unconstrained: **FIXED**  
    References:
    - `signal_layers/signal_generator.py:179`
    - `signal_layers/signal_generator.py:381`
    - `signal_layers/signal_generator.py:590`
    - `backtest/run_backtest.py:952`
    - `tests/test_liquidity_fallback_modes.py:132`

11. `#11` Broad exception swallowing / poor traceability: **FIXED**  
    References:
    - `core/exception_hygiene.py:40`
    - `main.py:395`
    - `core/startup_manager.py:212`
    - `core/data_engine.py:255`
    - `core/orchestrator.py:43`
    - `backtest/run_backtest.py:955`
    - `tests/test_exception_hygiene.py:19`

12. `#12` Config/test defaults mismatch: **FIXED**  
    References:
    - `config/config.yaml:44`
    - `tests/test_mtf_config_defaults.py:17`
    - `core/config_loader.py:175`

## Exception Hygiene Confirmation

In audited modules/hot paths, silent swallow patterns were removed:

- broad catches now either:
  - use `record_exception(...)` with traceback + context, or
  - are converted to specific exception types where appropriate.

Backtest now emits:

- `exceptions_caught_count`
- `exceptions_by_location`

References:

- `core/exception_hygiene.py:40`
- `backtest/run_backtest.py:955`
- `backtest/run_backtest.py:1690`

## Recommended Safe Demo Config

Use these runtime-safe defaults for demo:

```yaml
strategy:
  mtf_enabled: true
  liquidity_fallback_mode: CONSERVATIVE
ai:
  dxy_bias_enabled: false
```

Optional (if you want stricter confirmation):

```yaml
strategy:
  confirm_tf_enabled: true
  entry_structure_confirm_enabled: true
```

## Stability Confirmation

- Full test suite: `python -m pytest -q` -> **95 passed**
- Latest smoke backtest completed successfully:
  - `backtest/output/phaseS4C_smoke/20260216_050229`
  - report includes exception counters and no runtime crash

Pre-demo stabilization phase is complete for the 12-item checklist. System is stable for demo deployment under recommended config.

