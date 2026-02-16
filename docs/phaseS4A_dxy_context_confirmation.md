# Phase S4-A: DXY Context Expansion Confirmation

## Scope

Completed only Phase S4-A:

- Expanded DXY context mapping to both `BUY` and `SELL`
- Applied conservatively across common USD pairs (configurable)
- Added availability/apply counters for reporting
- Preserved default behavior (`dxy_bias_enabled=false`)

No execution/risk/order-placement logic was changed.

## What Changed

1) Conservative USD mapping and adjustment

- Implemented directional DXY adjustment for both sides:
  - USD quote symbols (e.g. `EURUSD`, `GBPUSD`, `XAUUSD`): stronger DXY biases downside
  - USD base symbols (e.g. `USDJPY`, `USDCAD`): stronger DXY biases upside
- Small configurable adjustment (`dxy_bias_strength`, default `5.0`)

Code refs:

- `ai_engine/context_processor.py:148` `compute_dxy_context_adjustment(...)`
- `ai_engine/context_processor.py:139` `_symbol_usd_role(...)`
- `ai_engine/context_processor.py:123` `_is_default_usd_symbol(...)`
- `ai_engine/scoring_matrix.py:54` applies adjustment into contextual score

2) Availability-safe degradation

- If DXY is unavailable/invalid:
  - no score adjustment
  - unavailable status propagated for counters/reporting

Code refs:

- `ai_engine/context_processor.py:35` `get_dxy_bias_status(...)`
- `ai_engine/scoring_matrix.py:79` includes `dxy_context` payload in scoring output

3) Config controls (default-off)

Added/used:

- `ai.dxy_bias_enabled: false`
- `ai.dxy_bias_strength: 5.0`
- `ai.dxy_symbols_allowlist: []` (empty => common USD set)

Code refs:

- `config/config.yaml:66`
- `config/config.yaml:67`
- `config/config.yaml:68`
- `ai_engine/context_processor.py:161`
- `ai_engine/context_processor.py:163`
- `ai_engine/context_processor.py:167`

4) Backtest counters

Added counters and aggregation:

- `dxy_unavailable_count`
- `dxy_applied_count` (histogram by symbol)

Code refs:

- `signal_layers/signal_generator.py:33` `LAST_DXY_CONTEXT_DIAGNOSTICS`
- `signal_layers/signal_generator.py:207` capture helper
- `signal_layers/signal_generator.py:690` per-call diagnostics publish
- `backtest/run_backtest.py:1119` runtime stats init
- `backtest/run_backtest.py:1449` runtime aggregation from signal diagnostics
- `backtest/run_backtest.py:931` report export

## Tests

Added/updated:

- `tests/test_dxy_bias_mapping.py:31`
  - verifies disabled-by-default behavior
  - verifies directional mapping for `EURUSD` and `USDJPY` (BUY/SELL)
- `tests/test_ai_engine.py:14` and `tests/test_ai_engine.py:32`
  - aligned with conservative configurable strength behavior

Result:

```bash
python -m pytest -q
```

- `88 passed`

## Smoke Backtests

1) Default config (DXY bias disabled)

- Run: `backtest/output/phaseS4A_smoke_default/20260216_043314`
- `dxy_unavailable_count = 0`
- `dxy_applied_count = {}`

2) Enabled (temporary override: `dxy_bias_enabled=true`, `dxy_bias=Bullish`)

- Run: `backtest/output/phaseS4A_smoke_enabled/20260216_043337`
- `dxy_unavailable_count = 0`
- `dxy_applied_count = {"XAUUSD": 30, "EURUSD": 10, "GBPUSD": 9}`

This confirms:

- no DXY effect when disabled
- DXY context is applied and observable when enabled
- no runtime breakage in smoke execution

