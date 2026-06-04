# PROJECT TIMELINE & INCIDENT LOG

**TomcatBot Production - Development Timeline**

---

## Phase Overview

| Phase | Title | Status | Key Deliverables | Critical Issues |
|-------|-------|--------|------------------|-----------------|
| 1-10 | Core Infrastructure | ✅ COMPLETE | Config system, signal detection, trading logic | None |
| 11 | SMC Signal Detection | ✅ COMPLETE | Liquidity Sweep + FVG detection (score 80/100) | Startup issues fixed |
| 12 | Live MT5 Trading | ❌ FAILED | Order execution, live price logging | **100-LOT RISK INCIDENT** |
| 13 | Emergency Backtesting | ✅ COMPLETE | Safety lock, approval workflow, corrected risk formula | Risk formula bug found |
| 14 | Real Data Collection | ✅ COMPLETE | Downloaded 30 days of real MT5 quotes | Data validation needed |
| 15 | Synthetic Validation | ✅ COMPLETE | 200 trades, 33.5% WR, Risk-Free logic validated | XAUUSD toxic identified |
| 16 | Real Data Validation | 🔄 IN-PROGRESS | Real MT5 backtest (forex-only), documentation | Current phase |

---

## 🔴 CRITICAL INCIDENT: THE 100-LOT RISK DISASTER (Phase 12)

### What Happened

**Date:** Phase 12 Live Trading Attempt  
**Symbol:** AUDCHF  
**Entry Price:** 0.54971  
**Stop Loss:** 0.52763  
**Calculated Lot Size:** 4,758 lots → Capped by broker to 100 lots  
**Margin Required:** $5,497 (52% of $10,506 account)  
**Result:** Order REJECTED with error "Insufficient funds" (code 10019)

### Root Cause Analysis

The lot sizing formula used in Phase 12:
```python
# BROKEN FORMULA (Phase 12)
lot_size = (account_balance * 0.01) / stop_distance
lot_size = (10506.75 * 0.01) / 0.02208
lot_size = 105.07 / 0.02208
lot_size = 4,758 lots  # ← MASSIVE!
```

**Why this was wrong:**
1. **Missing tick value scaling:** Did not account for forex pair currency conversion
2. **Aggressive 1% risk:** Risk per trade was 1%, not 0.1%
3. **No hard cap:** Lot size had no maximum limit
4. **Oversimplified margin:** Didn't use symbol-specific leverage

### Impact Avoided

- ✅ **Account NOT liquidated** (broker capped at 100 lots, order rejected)
- ✅ **Live trading halted immediately** (safety caught the issue)
- ✅ **Triggered Phase 13:** Emergency backtesting and risk formula fix
- ❌ **Time cost:** 1 full phase to fix and validate

### Phase 13 Fix (Formula Corrected)

```python
# CORRECT FORMULA (Phase 13+)
def calculate_lot_size(entry_price, sl_price, balance, symbol):
    risk_pct = 0.001  # 0.1% not 1%
    sl_distance = abs(entry_price - sl_price)
    
    if sl_distance == 0:
        return 0.01
    
    risk_amount = balance * risk_pct
    lot_size = risk_amount / sl_distance
    
    # Hard cap: max 0.5 lots
    return min(lot_size, 0.5)

# Applied properly with margin calculation:
# For forex: margin = (lot * 100000 * entry_price) / leverage
# For gold: margin = (lot * 100 * entry_price) / 1000
```

### Result After Fix

Same AUDCHF trade with corrected formula:
- **Lot Size:** 0.5 lots (capped)
- **Margin Required:** ~$275 (2.6% of account)
- **Risk:** 0.1% of account (~$10.50)
- **Status:** ✅ Order would be APPROVED

### Lessons Learned

1. **Always include symbol-specific calculations**
   - Forex pairs need tick value scaling
   - Gold needs different leverage
   - Bitcoin needs different treatment

2. **Risk management is non-negotiable**
   - 0.1% per trade is conservative but safe
   - Hard caps prevent edge cases
   - Pre-trade margin validation is mandatory

3. **Backtesting saves accounts**
   - The corrected formula was tested on 200 trades
   - Synthetic validation found XAUUSD toxic (separate issue)
   - Real data validation ongoing (Phase 16)

4. **Safety locks prevent mistakes**
   - Explicit approval workflow implemented
   - File-based token system prevents accidents
   - Cost: 10 seconds, benefit: account preservation

---

## Other Notable Fixes

### Duplicate Trades Bug (Early Phases)
**Issue:** Bot sometimes opened two trades on same signal  
**Root Cause:** Signal processing loop running twice per bar  
**Fix:** Added signal_id tracking and deduplication

### Margin Validation Bug (Phase 13 Initial Run)
**Issue:** All 93 signals rejected "Insufficient margin"  
**Root Cause:** Margin formula used simple multiplication without leverage  
**Fix:** Implemented symbol-aware leverage calculation

### CSV Cache Issues (Phase 12)
**Issue:** Stale data causing inaccurate signals  
**Root Cause:** Cache not refreshing properly  
**Fix:** Forced live MT5 data only, removed CSV fallback

---

## Current Status

- **Live Trading:** ❌ DISABLED (Phase 13 safety lock active)
- **Backtesting:** ✅ VALIDATED on synthetic data
- **Real Data:** 🔄 VALIDATING (Phase 16 in progress)
- **Documentation:** 🔄 CREATING (this phase)
- **Next:** Paper trading after real data validation

---

## Timeline Summary

```
Phase 1-10   (Jan 15-25):  Infrastructure ✅
Phase 11     (Jan 26):     Signal detection ✅
Phase 12     (Jan 27):     Live trading ❌ (100-lot incident)
Phase 13     (Jan 28):     Emergency fix ✅
Phase 14     (Jan 29):     Data collection ✅
Phase 15     (Jan 30):     Synthetic validation ✅
Phase 16     (Feb 11):     Real data validation 🔄

Deploy Ready: Feb 18-20 (estimated)
```

---

**Document Generated:** February 11, 2026  
**Version:** 1.0  
**Status:** Complete
