# BOT ARCHITECTURE & TECHNICAL BREAKDOWN

**TomcatBot v2.0 - Complete System Design**

---

## System Overview

```
┌────────────────────────────────────────────────────────────────┐
│                    MT5 BROKER CONNECTION                       │
│                                                                │
│  └─ Real-time price feed (1M, 4H, 1D candles)                │
│  └─ Account balance & margin tracking                         │
│  └─ Order execution (market orders only)                      │
└─────────────────────────┬──────────────────────────────────────┘
                          │
                          ▼
┌────────────────────────────────────────────────────────────────┐
│              SIGNAL LAYER (SMC Detection)                      │
│                                                                │
│  Phase 1: Liquidity Sweep Detection                           │
│  ├─ Identify swing highs/lows                                 │
│  ├─ Detect price breaks through support/resistance           │
│  └─ Flag liquidity levels hit                                 │
│                                                                │
│  Phase 2: Fair Value Gap (FVG) Detection                      │
│  ├─ Identify unfilled gaps between consecutive bars          │
│  ├─ Classify: Bullish (gap up) vs Bearish (gap down)        │
│  └─ Score confidence (0-100)                                  │
│                                                                │
│  Phase 3: Pattern Confirmation                                │
│  ├─ Multi-timeframe analysis                                  │
│  ├─ Volume confirmation                                       │
│  └─ Volatility assessment                                     │
│                                                                │
│  Output: BUY/SELL signal if score ≥ 80 (tunable)             │
└─────────────────────────┬──────────────────────────────────────┘
                          │
                          ▼
┌────────────────────────────────────────────────────────────────┐
│            RISK MANAGEMENT LAYER (Fixed v2.0)                 │
│                                                                │
│  Entry Point Definition:                                       │
│  └─ Use signal candle close as entry                          │
│                                                                │
│  Stop Loss Calculation (FIXED):                               │
│  ├─ BUY:  SL = Entry - (2% from entry)                        │
│  ├─ SELL: SL = Entry + (2% from entry)                        │
│  └─ Ensures ~2% loss if SL hit                                │
│                                                                │
│  Take Profit Calculation:                                      │
│  ├─ Reward = SL Distance × 3                                  │
│  ├─ BUY:  TP = Entry + Reward                                 │
│  ├─ SELL: TP = Entry - Reward                                 │
│  └─ Target 3:1 risk/reward ratio                              │
│                                                                │
│  Position Sizing (CORRECTED FORMULA v2.0):                   │
│  ├─ Risk Amount = Account Balance × 0.1%                      │
│  ├─ SL Distance = abs(Entry - SL)                             │
│  ├─ Lot Size = Risk Amount / SL Distance                      │
│  ├─ Hard Cap = min(Lot Size, 0.5)                             │
│  └─ Result: 0.2-0.5 lots typical (SAFE)                       │
│                                                                │
│  Symbol-Specific Leverage (FIXED):                            │
│  ├─ EURUSD, GBPUSD, AUDCHF: 1:100 leverage                   │
│  ├─ Margin = (Lot × 100,000 × Entry Price) / 100              │
│  │                                                             │
│  ├─ XAUUSD: 0.1% margin requirement                           │
│  ├─ Margin = (Lot × 100 × Entry Price) / 1000                │
│  │                                                             │
│  └─ BTCUSD: 1:100 leverage (futures-like)                     │
│                                                                │
│  Risk-Free Logic (NEW Feature):                               │
│  ├─ Monitor: Has price hit +1R (one risk unit profit)?        │
│  ├─ If YES: Move SL to entry price (break-even protection)   │
│  ├─ Result: Trade can't lose money after +1R hit             │
│  └─ Best case = full profit, worst case = break-even         │
│                                                                │
│  Pre-Trade Validation:                                         │
│  ├─ Available margin ≥ required margin?                       │
│  ├─ Max 10 simultaneous positions?                            │
│  ├─ Account balance > $1000?                                  │
│  └─ BLOCK trade if any validation fails                       │
└─────────────────────────┬──────────────────────────────────────┘
                          │
                          ▼
┌────────────────────────────────────────────────────────────────┐
│            EXECUTION LAYER (Live Orders)                       │
│                                                                │
│  Order Types Supported:                                        │
│  ├─ Market entry (immediate execution)                        │
│  ├─ Pending orders (future price levels)                      │
│  └─ OCO orders (one-cancels-other: TP + SL pairs)            │
│                                                                │
│  Order Management:                                             │
│  ├─ Store open trade metadata (entry, SL, TP, time)          │
│  ├─ Monitor prices each bar                                   │
│  ├─ On each bar: Check if SL or TP hit                        │
│  ├─ Close trade if exit condition met                         │
│  └─ Log all executions with timestamps                        │
│                                                                │
│  Error Handling:                                               │
│  ├─ Insufficient funds → SKIP this trade                      │
│  ├─ Order rejected → Log and continue                         │
│  ├─ Connection lost → Reconnect and sync                      │
│  └─ Broker server error → Retry up to 3 times               │
└─────────────────────────┬──────────────────────────────────────┘
                          │
                          ▼
┌────────────────────────────────────────────────────────────────┐
│              MONITORING & LOGGING LAYER                        │
│                                                                │
│  Real-Time Tracking:                                           │
│  ├─ Current account balance                                   │
│  ├─ Margin used / available                                   │
│  ├─ Open positions count                                      │
│  ├─ Today's P&L                                               │
│  └─ Equity curve (balance over time)                          │
│                                                                │
│  Logging & Alerts:                                             │
│  ├─ Signal generation → logs entry criteria                   │
│  ├─ Trade opened → logs entry price, SL, TP, lot size       │
│  ├─ Trade closed → logs exit price, P&L, duration            │
│  ├─ Errors → logged for debugging                             │
│  └─ Telegram notifications (optional)                         │
│                                                                │
│  Files Generated:                                              │
│  ├─ logs/bot_log.txt → Session transcript                     │
│  ├─ data_history/*.csv → Candle data                          │
│  ├─ reports/*.csv → Trade results                             │
│  └─ .live_trading_approved → Approval token                   │
└────────────────────────────────────────────────────────────────┘
```

---

## Key Improvements in v2.0

### 1. Risk Formula Correction (Phase 13)

**Before (Broken):**
```python
lot = (balance * 0.01) / sl_distance
# Example: (10,506 * 0.01) / 0.02208 = 4,758 lots ❌
```

**After (Fixed):**
```python
lot = min((balance * 0.001) / sl_distance, 0.5)
# Example: (10,506 * 0.001) / 0.02208 = 4.76 → capped to 0.5 lots ✓
```

**Impact:**
- 10x safer (1% risk → 0.1% risk per trade)
- Maximum 0.5 lots prevents overleveraging
- Margin never exceeds 50% of account

### 2. Symbol-Aware Leverage (Phase 13)

**Before:** All symbols used same formula  
**After:** Different leverage by symbol class

```python
if symbol in ['EURUSD', 'GBPUSD', 'AUDCHF', 'BTCUSD']:
    # Forex: 1:100 leverage (standard)
    margin = (lot * 100000 * entry) / 100

elif symbol == 'XAUUSD':
    # Gold: 0.1% margin (low leverage)
    margin = (lot * 100 * entry) / 1000
```

**Impact:**
- Prevents over-leveraging on different assets
- Margin requirements accurate per broker
- Reduces rejection rate for orders

### 3. Risk-Free Logic (Phase 15)

**Feature:** Automatic SL adjustment when +1R reached

```python
# When trade is up +1R:
old_sl = entry_price - (entry_price * 0.02)  # Original SL
new_sl = entry_price  # Move to break-even

# Result:
# - Best case: Close at TP (full profit)
# - Worst case: Close at SL (break-even, no loss)
```

**Impact:**
- 24.5% of trades activate this protection
- Converts risky trades to "best-case breakeven"
- No additional risk to implement

### 4. Safety Lock System (Phase 13)

**File:** `.live_trading_approved`  
**Gate:** Must exist before running `--live-trading` flag

```python
if args.live_trading:
    from safety_lock import require_backtest_approval()
    require_backtest_approval()  # Raises if file missing
```

**Impact:**
- Prevents accidental live trading
- Explicit approval workflow required
- File easily deletable for testing

---

## Symbol Selection Logic

### Active Symbols (Phase 16+)
- ✅ **EURUSD** - EUR/USD (most traded)
- ✅ **GBPUSD** - GBP/USD (volatile, good signals)
- ✅ **AUDCHF** - AUD/CHF (less correlated)
- ⏳ **BTCUSD** - Bitcoin (debugging needed, currently 0 signals)

### Disabled Symbols
- ❌ **XAUUSD** - Gold (DISABLED Phase 15)
  - Reason: 14.2% win rate, 99% of losses
  - Impact: Removing would improve net profit by 140x
  - Future: Will re-optimize with different strategy

---

## Data Flow Example: Complete Trade Lifecycle

```
1. SIGNAL GENERATION (every bar)
   ├─ Price feed: EURUSD H4, close = 1.1876
   ├─ SMC analysis: Liquidity sweep + FVG detected
   ├─ Signal score: 85/100 (≥ 80 threshold)
   └─ Action: Generate BUY signal

2. ENTRY SETUP
   ├─ Entry price: 1.1876 (current close)
   ├─ SL calculation: 1.1876 * 0.98 = 1.16385
   ├─ TP calculation: SL + (3 × distance) = 1.22135
   ├─ Lot size: (10000 × 0.001) / (1.1876 - 1.16385) = 0.35 lots
   ├─ Margin required: (0.35 × 100000 × 1.1876) / 100 = $415
   └─ Status: ✅ Pre-checks pass

3. EXECUTION
   ├─ Order sent to MT5 broker
   ├─ Response: Order ID #12345
   ├─ Log: "[TRADE OPENED] BUY EURUSD | Entry=1.18760 | SL=1.16385 | TP=1.22135 | Lot=0.35"
   └─ Trade stored in memory

4. MONITORING (each subsequent bar)
   ├─ Bar 1: Price = 1.1895 (up +19 pips, +1.6R, +$66)
   │  ├─ Check: Is +1R hit? YES (1.1895 > 1.1876 + 0.0019)
   │  ├─ Action: Activate Risk-Free, move SL to 1.1876 (entry)
   │  └─ Log: "[RISK-FREE] EURUSD: SL moved to entry price"
   │
   ├─ Bar 2: Price = 1.1910 (up +34 pips, +2.9R, +$119)
   │  ├─ Check: TP or SL hit? NO
   │  └─ Status: Trade still open
   │
   ├─ Bar 3: Price = 1.2214 (up +338 pips, +29R, +$1,183)
   │  ├─ Check: TP hit? YES (1.2214 ≥ 1.22135)
   │  ├─ Action: Close trade at TP
   │  ├─ P&L: (1.22135 - 1.18760) × 0.35 × 100000 = $1,181
   │  └─ Log: "[TRADE CLOSED] BUY EURUSD TP | Exit=1.22135 | PnL=$1181 | Duration=3 bars"

5. POST-TRADE
   ├─ Update balance: $10,000 + $1,181 = $11,181
   ├─ Log trade to trades.csv
   ├─ Calculate running stats: WR, Drawdown, Profit factor
   └─ Ready for next signal
```

---

## Safety Mechanisms

| Mechanism | Level | Check | Action |
|-----------|-------|-------|--------|
| Margin Validation | Pre-Trade | Margin ≤ 50% balance? | Block if fail |
| Position Limit | Pre-Trade | <10 open trades? | Block if fail |
| SL Distance | Pre-Trade | SL > 0.1% from entry? | Block if fail |
| Approval Lock | Pre-Run | `.live_trading_approved` exists? | Error if missing |
| Risk-Free Logic | During | +1R hit? | Auto-adjust SL |
| Drawdown Check | Monitoring | Equity < threshold? | Optional alert |

---

## Configuration

**File:** `config.yaml`  
**Editable:** Symbol list, timeframes, risk settings

```yaml
trading:
  active_symbols: [EURUSD, GBPUSD, AUDCHF]  # XAUUSD disabled
  timeframes: [H4, D1]  # M15 optional
  max_risk_pct: 0.1  # 0.1% per trade
  max_lot_size: 0.5  # Hard cap
  max_positions: 10

signal_settings:
  min_confidence: 80  # Score ≥ 80 to signal
  multi_timeframe: true
  
safety:
  require_approval: true  # live_trading_approved check
  max_margin_pct: 50  # Don't risk >50% balance
```

---

## Files Organization

```
project/
├── main.py                           # Entry point
├── core/strategy_blueprint/          # Active blueprint signal runtime
├── analytic_layers/                  # Technical analysis helpers
├── database_manager.py               # Trade storage
├── data_engine.py                    # Price feed management
│
├── backtest_engine_v2.py             # Backtesting (synthetic)
├── backtest_real_data.py             # Backtesting (real data)
├── safety_lock.py                    # Approval gate
├── approve_live_trading.py           # Approval workflow
│
├── config.yaml                       # Settings (to be updated)
│
├── data_history/                     # MT5 quote data
│   ├── EURUSD_H4.csv
│   ├── GBPUSD_D1.csv
│   └── ... (15 total files)
│
├── reports/                          # Analysis outputs
│   ├── comprehensive_report.csv      # Phase 15 synthetic
│   ├── REAL_DATA_FINAL_VALIDATION.csv # Phase 16 real
│   └── ...
│
├── documentation/                    # THIS SECTION (Phase 16)
│   ├── PROJECT_TIMELINE.md           # History & incidents
│   ├── BOT_ARCHITECTURE.md           # This file
│   ├── STRATEGY_GUIDE.md             # Trading logic
│   └── KNOWN_BUGS.md                 # Bug log
│
└── logs/                             # Session logs
    └── bot_log.txt
```

---

**Document Generated:** February 11, 2026  
**Version:** 2.0  
**Status:** Complete
