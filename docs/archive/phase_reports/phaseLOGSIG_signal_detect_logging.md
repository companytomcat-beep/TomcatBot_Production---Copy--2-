# PHASE LOGSIG — Colored Signal Detection Logging

## Config Keys

Added under top-level `logging`:

```yaml
logging:
  signal_detect_log_enabled: false
  signal_detect_log_min_level: DEBUG
  signal_detect_rate_limit_per_bar: true
  signal_detect_include_features: true
  signal_detect_log_even_if_rejected: true
```

Behavior:
- `signal_detect_log_enabled=false` keeps legacy behavior (no new signal-event logs).
- `signal_detect_rate_limit_per_bar=true` limits `SIGNAL_DETECTED` to max 1 per symbol/bar/direction.
- `signal_detect_include_features=true` includes sweep/source/features when available.
- `signal_detect_log_even_if_rejected=true` logs detected candidates even if later rejected.

## Where Logs Are Emitted

- Candidate layer: `signal_layers/signal_generator.py`
  - `SIGNAL_DETECTED`
  - `SIGNAL_ACCEPTED`
  - `SIGNAL_REJECTED` (e.g., `STALE_SWEEP_CANDIDATE`, `SCORE_BELOW_THRESHOLD`, `AI_CONTEXT_REJECTED`, `LEVEL_BUILD_FAILED`)
- MTF gate: `core/mtf_utils.py`
  - `SIGNAL_REJECTED` (e.g., `MTF_TREND_NEUTRAL`, `ENTRY_STRUCTURE_GATE_FAIL`, `LIQUIDITY_CONTEXT_GATE_FAIL`)
- Execution/risk rejections:
  - `main.py`
  - `main_dry_run_pipeline.py`
  - `backtest/run_backtest.py`
  - Emits `SIGNAL_REJECTED` with reason codes like `INVALID_LEVELS_*` and `RISK_CALC_*`.

## Console Colors

Implemented in `core/colored_logger.py`:
- BUY -> green
- SELL -> red

Colors are applied by console formatter only (`SignalConsoleFormatter`).
File logs remain plain text (no ANSI injection into message body).

## Example Console Output

```text
event=SIGNAL_DETECTED | symbol=EURUSD | direction=BUY | tf=M15 | bar_idx=412 | raw_score=60.00 | reason=SCORE_BELOW_THRESHOLD
event=SIGNAL_REJECTED | symbol=EURUSD | direction=BUY | tf=M15 | reason=SCORE_BELOW_THRESHOLD
event=SIGNAL_ACCEPTED | symbol=XAUUSD | direction=SELL | tf=M15 | entry=2350.12000 | sl=2361.40000 | tp=2327.56000 | raw_score=88.50
```

## How To Enable

Set in `config/config.yaml`:

```yaml
logging:
  signal_detect_log_enabled: true
  signal_detect_log_min_level: INFO
  signal_detect_rate_limit_per_bar: true
  signal_detect_include_features: true
  signal_detect_log_even_if_rejected: true
```
