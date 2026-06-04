You are Codex operating inside the TomcatBot repo. Goal: implement the ITEE engine (Institutional Trend Exhaustion Engine) exactly 1:1 to the spec below, as a deterministic analysis module. Do NOT change trading behavior yet—only add this module + tests + docs + optional feature-flagged integration (OFF by default).

LANGUAGE: Python 3.11. Follow repo patterns for config, logging, tests. Docs in Persian. No network calls.

========================
0) EXECUTION RULES
========================
- First inspect repository structure, existing config loader, logging, state, and test framework.
- Create a task board markdown file first and follow it. If stuck, consult it.
- Implement in small, reviewable patches; run unit tests frequently.
- Keep module pure: it takes candle arrays (OHLCV) and returns a result object (no MT5 calls).
- Exclude the current/live (unclosed) candle from all computations.

========================
1) DELIVERABLES (FILES)
========================
A) New module package (adapt paths to repo conventions):
- core/itee/
  - __init__.py
  - models.py           # dataclasses/pydantic models
  - alignment.py        # UTC normalization, top-down alignment D1/H4/H1, gap handling
  - indicators.py       # EMA20, ATR14 (True Range), SMA50(close), SMA(ATR14,50), SMA/Std(vol,20)
  - pivots.py           # fractals N=2 (and minor N=1) swing detection
  - engines_mid.py      # MID slope_norm and MID score mapping
  - engines_veff.py     # VEFF z-score volume divergence detection and score
  - engines_stem.py     # STEM extension score
  - engines_vrsd.py     # VRSD ratio and score
  - engines_mse.py      # MSE score state machine (BOS, fatigue, minor break, CHoCH)
  - mtf.py              # per-TF label UP/DOWN/RANGE + mtf_bias state machine
  - engine.py           # orchestrator analyze_itee(d1,h4,h1)
  - telemetry.py        # JSON export + concise summary logs

B) Tests:
- tests/test_itee_alignment.py
- tests/test_itee_indicators.py
- tests/test_itee_pivots_structure.py
- tests/test_itee_mid_veff_stem_vrsd_mse.py
- tests/test_itee_mtf_bias.py
- tests/test_itee_golden_fixture.py

C) Docs:
- docs/itee_spec.md (Persian, full formulas + thresholds + examples)
- docs/itee_task_board.md (created first)

D) Optional feature-flagged integration (OFF by default):
- Add config entries; wire analysis to run in live/dry/backtest pipelines without changing trade decisions.
- When enabled, dump result JSON to a run folder and log summary.

========================
2) INPUT CONTRACT
========================
Inputs are 3 timeframes: D1, H4, H1. Each is an array of candles:
- candle: {timestamp (Unix seconds UTC), open, high, low, close, volume}
- Volume is mandatory.
- Minimum 200 candles per TF; recommended 500. Module must validate.
- Exclude the last candle if it is not closed (caller should mark; if not, implement a config flag assume_last_closed=False and drop last candle).
- Timezone: normalize to UTC (timestamps already UTC but validate).

Top-Down Alignment:
- Each D1 candle corresponds to exactly 6 H4 candles and 24 H1 candles by open-time timestamps.
- Use open-time alignment (timestamp=period open). Implement mapping by timestamp buckets.
- If minor gaps < 3 consecutive candles: forward-fill with O=H=L=C=prev_close and volume=0.
- If gap > 3 consecutive candles: raise DataError and stop analysis.

========================
3) OUTPUT CONTRACT (ITEE Result)
========================
Create ITEEResult with:
- per_tf: {D1: TFResult, H4: TFResult, H1: TFResult}
- mtf_bias: {D1: label, H4: label, H1: label, combined_bias: string}
- trend_exhaustion_score (TES float 0..100)
- exhaustion_probability (0..100) (if not defined, set equal to TES for now, and document)
- trend_phase enum ["Strong","Weakening","Near Exhaustion","Exhausted"] derived from TES thresholds
- engines scores and statuses for the BASE TF (H4) + optionally each TF
- reversal_zones: array of {level: float, type: string} (compute from last swing high/low and key POIs; if ambiguous, implement minimal: last swing high as invalidation, last BOS mitigation zone if detected)
- flags: {data_error, no_trade, uncertain, choppy, reason}

TFResult should include:
- label: UP/DOWN/RANGE
- indicators snapshot: EMA20, ATR14, SMA_close50, SMA_ATR50, SMA_vol20, STD_vol20
- pivots/swings (N=2 and minor N=1)
- structure events: BOS/CHoCH and minor breaks
- engine scores: MID, VEFF, STEM, VRSD, MSE and component diagnostics

Provide .to_json().

========================
4) CORE FORMULAS / ENGINES (1:1 SPEC)
========================
4.1 Swings / Pivots
- Use fractals N=2 (5-candle):
  Swing High at i if high[i] > high[i-2], high[i-1], high[i+1], high[i+2]
  Swing Low at i if low[i] < low[i-2], low[i-1], low[i+1], low[i+2]
- Minor swings use N=1 (3-candle) for “Internal Break”.

4.2 Structure rules
- BOS/CHoCH require BODY CLOSE beyond swing (close-only; wick does NOT count for break).
- Current (unclosed) candle is excluded from all structure + indicators to avoid repaint.

4.3 TES (Trend Exhaustion Score)
Each engine outputs 0..100; TES is weighted average:
TES = (MID*0.40) + (VRSD*0.20) + (VEFF*0.20) + (MSE*0.10) + (STEM*0.10)

No additional normalization.

4.4 MID (Momentum Integrity Detector)
- Compute EMA20 on close.
- Compute ATR14 using True Range:
  TR = max(high-low, abs(high-prev_close), abs(low-prev_close))
  ATR14 = SMA(TR,14)
- Compute slope of EMA20 via linear regression slope over window n=10 (on last 10 EMA points).
- Normalize:
  slope_norm = LinearRegressionSlope(EMA20 over 10) / ATR14
- Score mapping (for bearish use absolute / sign logic):
  For UP trend context use slope_norm:
    if slope_norm > 0.5 => MID in [0..20] (Strong)
    if 0.1 <= slope_norm <= 0.5 => MID in [20..60] (Weakening)
    if slope_norm < 0.1 => MID in [60..100] (Exhaustion)
Implement a deterministic linear interpolation inside each band:
  e.g. slope_norm=0.5 => MID=20, slope_norm=0.1 => MID=60.
For negative slope, treat similarly but direction is DOWN.

4.5 VEFF (Volume Efficiency Engine)
- Compute SMA(vol,20) and StdDev(vol,20)
- z_vol = (vol - SMA_vol20)/Std_vol20
- Volume divergence at peaks:
  Let Peak1 and Peak2 be consecutive swing highs (N=2) where price_peak2 > price_peak1
  Divergence if z_vol(peak2) <= z_vol(peak1) - 1.0
  If divergence holds => VEFF score = 100
Else: implement graded scoring:
  - If no divergence => VEFF=0
  - If partial (difference between 0 and 1.0) => map linearly to 0..100
Document and keep deterministic.

4.6 STEM (Statistical Trend Extension Model)
- SMA_close50 on close
- Extension = abs(close - SMA_close50)/ATR14
- If Extension >= 3.0 => STEM=100
- If Extension <= 1.0 => STEM=0
- Else: STEM = ((Extension-1.0)/2.0)*100

4.7 VRSD (Volatility Range / Compression)
- SMA_ATR50 = SMA(ATR14,50)
- R_vol = ATR14 / SMA_ATR50
- VRSD score:
  if R_vol <= 0.5 => 100
  elif 0.5 < R_vol < 1.5 => 100*(1.5 - R_vol)
  elif R_vol >= 1.5 => 0
Statuses:
  Normal Expansion: R_vol >= 1.0 (score < 50)
  Compression: 0.7 <= R_vol < 1.0 (score 50..80)
  Extreme Compression: R_vol < 0.7 (score > 80)

4.8 MSE (Market Structure Engine)
Score is discrete based on latest structural state:
- If last structural event is BOS => MSE=10 (Healthy)
- If price is inside the last confirmed swing range (no new HH/LL) and no CHoCH => MSE=40 (Fatigue)
- If an internal minor swing (N=1) breaks against trend => MSE=70 (Internal Break)
- If CHoCH occurs (close below swing low in uptrend OR close above swing high in downtrend) => MSE=100
Mixed structure: if HH formed but HL broke, prioritize CHoCH => 100

You must implement a deterministic state machine to track:
- last major swing high/low (N=2)
- last minor swing high/low (N=1)
- last BOS/CHoCH events
- “Fatigue” when no new major extreme after a configurable number of candles OR price trapped between last major swings (use last major swing high/low bounds).

4.9 Trend Label per timeframe
Use MSE and MID slope_norm:
- UP: (MSE < 70) AND (slope_norm > 0.1)
- DOWN: (MSE < 70) AND (slope_norm < -0.1)
- RANGE: (MSE >= 70) OR (abs(slope_norm) <= 0.1)

4.10 Transition / No-Trade / Choppy rules
- Uncertain/Reduce Risk when 50 <= TES <= 70 (static thresholds)
- Choppy market when on H4, Body-to-Wick ratio in 5 consecutive candles < 0.3:
  body = abs(close-open)
  wick = (high-low) - body ; if wick<=0 treat ratio as 1.0
  body_to_wick = body / (wick + 1e-9)
  if 5 consecutive body_to_wick < 0.3 => choppy=True => no_trade=True
- Data gaps unresolved => data_error=True => no_trade=True
- Always exclude current candle.

4.11 MTF Bias combination (logical filter)
Implement calculate_mtf_bias(D1_trend, H4_trend) as provided:
- UP+UP => Bullish_Trend
- UP+DOWN => Bullish_Pullback
- DOWN+DOWN => Bearish_Trend
- DOWN+UP => Bearish_Pullback
- D1=RANGE => Choppy_Wait
- else Conflict
Role of H1:
- If combined_bias is Bullish_Pullback: wait for H1 label to flip to UP (CHoCH bullish on H1) before marking “entry_ready”
- If Bearish_Pullback: wait for H1 label to flip to DOWN similarly

========================
5) UNIT TESTS (MANDATORY)
========================
- Indicator tests: ATR14 TR, EMA20, SMA50 close, SMA_ATR50, z_vol
- Pivot tests: N=2 and N=1 fractals detection deterministic
- MID tests: regression slope over 10 points; slope_norm thresholds; score interpolation
- VEFF tests: divergence rule z_vol peak2 <= peak1-1.0 triggers 100
- STEM tests: extension mapping
- VRSD tests: piecewise scoring and thresholds
- MSE tests: BOS->10, Fatigue->40, Minor break->70, CHoCH->100
- Label tests: UP/DOWN/RANGE thresholds around 0.1 and MSE 70
- No-trade tests: TES in [50,70] => uncertain, choppy rule triggers
- MTF bias tests: decision matrix + H1 gating to entry_ready

Golden fixture:
- Build a deterministic 30-candle H4 dataset matching the spec example (you may concretize the “1-15 ...” section into explicit OHLCV numbers so tests are reproducible).
- Assert key outputs at candle 25 equivalent: MID≈60, VEFF≈95/100 depending on your graded mapping, STEM≈28, VRSD≈22, MSE=100, TES≈60.2 (allow small float tolerance).
Also create minimal D1 and H1 fixtures (200 candles can be synthetic repeat patterns) to satisfy validation, but focus assertions on H4.

========================
6) CONFIG + INTEGRATION (OFF BY DEFAULT)
========================
Add to config yaml(s):
- itee.enabled: false
- itee.min_candles: 200
- itee.recommended_candles: 500
- itee.dump_json: true/false
- itee.exclude_last_candle: true
Wire module call in analysis pipeline for live/dry/backtest only when enabled; log summary and optionally dump JSON; do NOT change trading decisions.

========================
7) DOCS
========================
Write docs/itee_spec.md in Persian:
- explain each engine, all formulas, thresholds, and the state machine
- include “تعریف Done” and how to run tests

========================
8) IMPLEMENTATION STEPS (TASK BOARD FIRST)
========================
Step 1: Create docs/itee_task_board.md with all tasks grouped, checkboxes.
Step 2: Implement models + indicators + tests.
Step 3: Implement pivots + structure state + tests.
Step 4: Implement MID/VEFF/STEM/VRSD/MSE engines + tests.
Step 5: Implement mtf bias + H1 gating + tests.
Step 6: Implement engine orchestrator analyze_itee() + telemetry.
Step 7: Add config + feature-flag integration (OFF).
Step 8: Golden fixture tests.
Step 9: Run full tests; provide final report listing files changed and commands to run.

Now start by inspecting repo, creating the task board file, then implementing in order. At the end, output a concise report of deliverables and test commands.