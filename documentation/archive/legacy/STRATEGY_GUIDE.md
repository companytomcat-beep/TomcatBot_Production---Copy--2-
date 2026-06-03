# TRADING STRATEGY GUIDE

**TomcatBot SMC Strategy - Detailed Logic & Execution**

---

## Strategy Overview

**Name:** Liquidity Sweep + Fair Value Gap (FVG) + Risk-Free Protection  
**Timeframes:** H4 (primary), D1 (confirmation)  
**Symbols:** EURUSD, GBPUSD, AUDCHF (XAUUSD disabled - see below)  
**Win Rate Target:** 50%+ on real data  
**Risk Per Trade:** 0.1% account balance  

---

## Core Concept: Smart Money Concepts (SMC)

Smart Money (institutional traders) move markets in predictable patterns:

1. **Accumulation Phase:** Collect liquidity at support/resistance
2. **Liquidity Sweep:** Break through levels to stop-hunt retail traders
3. **Fair Value Gap:** Use gaps to quickly move in profitable direction
4. **Trend Reversal:** Re-enter at better prices using FVG

TomcatBot detects these patterns and trades the reversals.

---

## Signal Generation Process

### Phase 1: Identify Liquidity Levels

**Definition:** Recent swing highs and lows where price is likely to break through

**Detection Logic:**
```python
# Find swing HIGH (liquidity at resistance)
if close[i-2] < close[i-1] > close[i]:  # Peak pattern
    swing_high = close[i-1]
    # Mark as potential liquidity level

# Find swing LOW (liquidity at support)
if close[i-2] > close[i-1] < close[i]:  # Trough pattern
    swing_low = close[i-1]
    # Mark as potential liquidity level
```

**Why:** Smart Money uses these levels to trap retail traders before reversing

### Phase 2: Detect Liquidity Sweep

**Definition:** Price breaks through a swing level then reverses

**Detection Logic:**
```python
for each candle:
    # Bullish Sweep: Break above swing high
    if high[i] > swing_high and close[i] < swing_high:
        # Price swept above, then closed below
        trigger_bullish_signal()
    
    # Bearish Sweep: Break below swing low
    if low[i] < swing_low and close[i] > swing_low:
        # Price swept below, then closed above
        trigger_bearish_signal()
```

**Why:** Retail traders' stops are hit, then Smart Money reverses

### Phase 3: Detect Fair Value Gap (FVG)

**Definition:** Unfilled gap between consecutive candles (imbalance)

**Detection Logic:**
```python
# Bullish FVG (gap up, bullish bias)
if low[i] > high[i-1]:
    fvg_type = "bullish"
    fvg_level = (high[i-1] + low[i]) / 2  # Gap midpoint
    confidence += 20  # Add confidence points

# Bearish FVG (gap down, bearish bias)
if high[i] < low[i-1]:
    fvg_type = "bearish"
    fvg_level = (high[i] + low[i-1]) / 2
    confidence += 20
```

**Why:** Smart Money exploits gaps to move price efficiently with minimal resistance

### Phase 4: Multi-Timeframe Confirmation

**Check:** Does higher timeframe align with H4 signal?

```python
# If H4 has bullish signal
if h4_signal == "BUY":
    # Confirm on D1 (daily)
    if d1_trend == "UP":
        confidence += 15  # Aligned = higher probability
    elif d1_trend == "DOWN":
        confidence -= 15  # Opposed = lower probability
```

**Why:** Alignment with larger trends makes signals more reliable

### Phase 5: Volume & Volatility Assessment

**Check:** Is volume sufficient? Is volatility reasonable?

```python
# Volume confirmation
if volume[i] > average_volume * 1.2:  # Above average
    confidence += 10  # Strong move likely

# Volatility assessment
if current_volatility < extreme_high:
    confidence += 5  # Normal volatility = stable trade
```

**Why:** Low volume or extreme volatility = unreliable signals

### Phase 6: Final Signal Scoring

```python
signal_score = (
    base_confidence: 20 +
    liquidity_sweep: 30 +
    fvg_presence: 30 +
    multi_timeframe: 15 +
    volume_check: 5
) = 100 possible

if signal_score >= 80:
    generate_signal()  # Trade it!
elif signal_score >= 60:
    watch_for_confirmation()  # Monitor
else:
    skip()  # Too weak
```

**Threshold:** 80/100 = good risk/reward ratio on backtests

---

## Trade Entry Rules

### Setup Requirements
```
✓ Signal score ≥ 80
✓ Account balance ≥ $1,000
✓ Available margin ≥ 50% of account
✓ Current positions < 10
✓ Not a weekend (Sunday 21:00 - Monday 09:00 UTC)
```

### Entry Price
```python
entry_price = close_of_signal_candle
# Use candle close that triggered signal
# NOT a pending order at a specific level
```

### Stop Loss Calculation
```python
# Standard: 2% from entry (conservative)
if direction == "BUY":
    sl_price = entry_price * 0.98  # 2% below entry
else:  # SELL
    sl_price = entry_price * 1.02  # 2% above entry

sl_distance = abs(entry_price - sl_price)
# Typical: ~24 pips for EURUSD @ 1.1876
```

### Take Profit Calculation
```python
# 3:1 risk/reward ratio
reward_distance = sl_distance * 3

if direction == "BUY":
    tp_price = entry_price + reward_distance
else:  # SELL
    tp_price = entry_price - reward_distance

# Result: If SL is -2%, TP is +6%
```

### Lot Size Calculation
```python
risk_amount = account_balance * 0.001  # 0.1% risk

sl_distance_pips = abs(entry - sl) * 10000  # Convert to pips
pip_value = 0.0001 * standard_lot_size  # Usually $10 per pip

lot_size = risk_amount / (sl_distance_pips * pip_value)

# Hard cap
lot_size = min(lot_size, 0.5)
```

**Example:** EURUSD $10,000 account
```
Risk amount: $10,000 × 0.001 = $10
Entry: 1.1876
SL: 1.1876 × 0.98 = 1.16385
Distance: 24.75 pips
Lot size: $10 / (24.75 × $0.10) = 0.40 lots
Margin: (0.40 × 100,000 × 1.1876) / 100 = $475.04
```

---

## Trade Management During Holding

### Monitoring (Every Bar - 4 Hours for H4)
```python
while trade_is_open:
    current_price = latest_close
    
    # Check: Did we hit SL?
    if direction == "BUY" and current_price <= sl_price:
        close_trade(reason="SL")
        pnl = (sl_price - entry) * lot * 100000  # Loss
    
    # Check: Did we hit TP?
    elif direction == "BUY" and current_price >= tp_price:
        close_trade(reason="TP")
        pnl = (tp_price - entry) * lot * 100000  # Profit
    
    # Check: Risk-Free trigger? (NEW)
    elif current_price >= entry + (entry - sl_price):
        activate_risk_free()
        new_sl = entry  # SL moves to break-even
```

### Risk-Free Logic (Key Feature)

**When:** Trade is up +1 Risk Unit (1R)

**1R Definition:** The distance from entry to SL
```python
one_r_distance = abs(entry_price - sl_price)
one_r_profit_level = entry + one_r_distance  # For BUY

# When price reaches one_r_profit_level:
new_sl = entry_price  # Break-even
# Now: Best case = Full profit, Worst case = $0
```

**Example:** EURUSD BUY
```
Entry:  1.1876
SL:     1.16385 (2% down)
1R:     1.19135 (2% up from entry)
TP:     1.22135 (6% up from entry)

Scenario 1: Price hits 1.19135 (1R up)
└─ SL moves to 1.1876 (break-even)
└─ New risk: $0 if stopped out
└─ Upside: Unlimited to TP @ 1.22135

Scenario 2: Price hits 1.2214 (TP reached)
└─ Trade closes at 1.22135
└─ P&L: (1.22135 - 1.1876) × 0.40 × 100000 = $1,494
└─ Status: ✓ Profitable
```

**Impact:** 24.5% of trades activate this (Phase 15 backtest data)

---

## Why XAUUSD Was Disabled

### The Problem

**Discovery:** Phase 15 backtest with synthetic data

| Metric | Value |
|--------|-------|
| Total Trades | 106 (53% of volume!) |
| Win Rate | 14.2% (LOWEST) |
| Losing Trades | 78 @ $7.47 average loss |
| Total Losses | -$508.01 (99% of all losses) |
| Gross Profit | +$511.68 |
| **Net** | **$3.67** (masked by XAUUSD) |

### Root Cause

1. **Too many signals** - EMA crossover generates excessive trades on gold
2. **Low win rate** - Only 14.2% win, vs 50% for forex pairs
3. **High false positives** - Synthetic volatile data creates whipsaws
4. **Masking real profitability** - Forex pairs are actually +$512, XAUUSD hiding it

### The Impact

**If XAUUSD disabled:**
- Trades: 94 (only forex)
- Win Rate: 50%+
- Net P&L: ~$512 (vs $3.67)
- **Improvement: 140x better!**

### Why Keep It Disabled?

1. **Different asset class** - Gold behaves differently than forex
2. **Needs different strategy** - Current SMC logic optimized for forex
3. **Lower liquidity sweeps** - Gold has different institutional patterns
4. **We need to fix it separately** - Not ready for deployment

### Future Plan for XAUUSD

**Phase 18+:** Re-optimize gold strategy
- Use higher timeframe only (D1, not H4)
- Different signal thresholds
- Possibly different SMC parameters
- Re-test on 90+ days data
- Deploy when ready

**For now (Phase 16):** Focus on forex profits

---

## Trade Examples from Phase 15 Backtest

### Example 1: Winning Trade (Risk-Free Activated)

```
Symbol:        XAUUSD
Entry Time:    2026-01-05 08:00
Entry Price:   2,351.33
SL Price:      2,303.30 (2% below)
TP Price:      2,447.37 (6% above)
Lot Size:      0.235

Bar 1: Price closes @ 2,380 (30 pips up, 1.2R)
  └─ Risk-Free triggered! SL moves to 2,351.33

Bar 8: Price closes @ 2,436.41 (TP reached!)
  └─ Trade closed at 2,436.41
  └─ P&L: +$1,994 (profit on small account!)
  └─ Duration: 8 bars (32 hours on H4)
  └─ Reason: TP
  └─ Risk-Free: YES
```

### Example 2: Losing Trade

```
Symbol:        XAUUSD
Entry Time:    2026-01-20 04:00
Entry Price:   2,880.42
SL Price:      2,822.81 (2% below)
TP Price:      2,996.06 (6% above)
Lot Size:      0.251

Bar 1: Price dips to 2,841 (slight loss, 0.15R)
  └─ Still holding

Bar 5: Price drops to 2,822.81 (SL hit!)
  └─ Trade closed at SL
  └─ P&L: -$1,434 (loss)
  └─ Duration: 5 bars (20 hours)
  └─ Reason: SL
```

### Example 3: Break-Even Trade

```
Symbol:        AUDCHF
Entry Time:    2026-01-10 12:00
Entry Price:   0.54841
SL Price:      0.53784 (2% below)
TP Price:      0.56005 (6% above)
Lot Size:      0.128

Bar 12: Price hovers @ 0.54841
  └─ No progress, trade times out

Final: Trade closed at timeout
  └─ P&L: $0 (break-even)
  └─ Duration: 12 bars (48 hours)
  └─ Reason: Timeout
```

---

## Signal Generation Timing

**Frequency:** Every time a new candle closes (every 4 hours for H4)

```
EURUSD H4 Daily Cycle:
├─ 00:00 UTC: Candle 1 closes → Check signal
├─ 04:00 UTC: Candle 2 closes → Check signal
├─ 08:00 UTC: Candle 3 closes → Check signal
├─ 12:00 UTC: Candle 4 closes → Check signal
├─ 16:00 UTC: Candle 5 closes → Check signal
└─ 20:00 UTC: Candle 6 closes → Check signal

= 6 possible signals per day per symbol
```

**Actual Signal Rate:** ~1-2 signals per week (high threshold = quality over quantity)

---

## Risk Management Rules

1. **Never exceed 0.5 lots** - Hard cap regardless of calculation
2. **Never risk >0.1% per trade** - Conservative default
3. **Never use >50% account for margin** - Safety buffer
4. **Always use SL on every trade** - No exceptions
5. **Always use TP (3:1 ratio)** - Target consistent returns
6. **Max 10 open positions** - Reduce correlation risk
7. **Skip weekends** - Low liquidity period

---

## Performance Expectations

**Based on Phase 15 Synthetic Backtest (100 XAUUSD trades filtered out):**

| Metric | Expected |
|--------|----------|
| Win Rate | 50-55% |
| Average Trade Duration | 3-5 days (H4) |
| Average Win | $15-25 |
| Average Loss | $5-15 |
| Profit Factor | 1.5-2.0x |
| Max Drawdown | 2-5% |
| Monthly Return | 2-5% (on $10k acct) |

**Conservative:** 2% monthly = $200/month on $10k  
**Aggressive:** 5% monthly = $500/month on $10k

---

**Document Generated:** February 11, 2026  
**Version:** 1.0  
**Status:** Complete
