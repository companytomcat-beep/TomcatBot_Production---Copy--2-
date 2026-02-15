# Phase C - Sweep/Entry Anchoring Fix (Confirmation)

## Scope
- Decoupled sweep anchoring from single `eql_idx`/`eqh_idx` assumptions.
- Added causal sweep-candidate discovery against both:
  - EQ pools (EQL/EQH)
  - recent swing lows/highs
- Kept execution/risk/order placement untouched.

## What Changed
1. `signal_layers/sweep_detector.py`
- `check_liquidity_sweep(...)` now supports tolerance-based near-level checks.
  - `signal_layers/sweep_detector.py:82`
- Added `collect_sweep_candidates(...)`:
  - scans anchors from EQ pools + swings
  - supports missing indices (`indices=None`)
  - enforces post-formation semantics (no pre-formation acceptance)
  - emits candidate records with:
    - `time/index`, `direction`, `swept_level_price`, `distance_to_level`,
      `volume_confirmed`, `divergence`, `formed_idx`, `source`
  - emits counters + rejected reason histogram
  - `signal_layers/sweep_detector.py:172`

2. `signal_layers/signal_generator.py`
- Added candidate-based anchoring flow for BUY/SELL:
  - BUY scan uses bearish sweep candidates
  - SELL scan uses bullish sweep candidates
  - `signal_layers/signal_generator.py:244`
  - `signal_layers/signal_generator.py:406`
- Added stale-candidate gate (`sweep_signal_max_age_bars`, default 3) to prevent reusing old sweeps.
  - `signal_layers/signal_generator.py:142`
  - `signal_layers/signal_generator.py:265`
  - `signal_layers/signal_generator.py:428`
- Added sweep diagnostics snapshot for reporting aggregation:
  - `LAST_SWEEP_DIAGNOSTICS`
  - `signal_layers/signal_generator.py:29`
  - `signal_layers/signal_generator.py:543`

3. `backtest/run_backtest.py`
- Added sweep diagnostics aggregation into `runtime_flow_stats`:
  - `sweep_candidates_found`
  - `sweep_candidates_buy_found`
  - `sweep_candidates_sell_found`
  - `sweep_candidates_rejected_reason` histogram
  - `backtest/run_backtest.py:976`
  - `backtest/run_backtest.py:1103`

4. Tests
- Added `tests/test_sweep_anchoring.py`
  - `test_sweep_detected_and_used_when_eql_idx_none` (`indices=None`)
    - `tests/test_sweep_anchoring.py:46`
  - `test_post_formation_sweep_detected_later` (sweep after level formation)
    - `tests/test_sweep_anchoring.py:92`
  - `test_sweep_candidate_no_lookahead_stable_on_overlap` (incremental stability)
    - `tests/test_sweep_anchoring.py:111`

## Validation
1. Unit tests
- Command: `PYTHONPATH=. pytest -q`
- Result: `56 passed`

2. MTF smoke before/after (same setup)
- Symbols: `EURUSD, GBPUSD, XAUUSD`
- Period: `1 month`
- Config: `mtf_enabled=true`, `sell_signals_enabled=true`, `confirm_tf_enabled=true`

Before (Phase B baseline):
- Run: `backtest/output/20260215_044313`
- Trades: `19`
- Net PnL: `+105.4181`
- Side counts: `BUY=6`, `SELL=13`

After (Phase C):
- Run: `backtest/output/20260215_062939`
- Trades: `25`
- Net PnL: `+175.1094`
- Side counts: `BUY=16`, `SELL=9`
- `runtime_flow_stats` now includes sweep counters:
  - `sweep_candidates_found=52660`
  - `sweep_candidates_rejected_reason` includes:
    - `NO_SWEEP_AFTER_FORMATION`
    - `STALE_SWEEP_CANDIDATE`
    - `MAX_CANDIDATES_REACHED`

Interpretation:
- Trade count increased (`19 -> 25`) but remained controlled (no runaway explosion).
- Sweep-based opportunities were not suppressed; scheduled/executed trades remained active with higher realized net result in this smoke.

## Safety / Compatibility
- No changes in execution, risk sizing, SL/TP execution, or order placement modules.
- MTF-disabled legacy mode remains intact.
- Sweep candidate logic is causal and tested for overlap/incremental stability.
