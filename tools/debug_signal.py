import os, sys
sys.path.insert(0, os.getcwd())
import pandas as pd
from core.strategy_blueprint.market_structure import identify_swings, detect_structure
from core.strategy_blueprint.liquidity_levels import find_equal_levels
from core.strategy_blueprint.liquidity_sweep import check_liquidity_sweep

recs = [
    {'open': 0.98, 'high': 1.05, 'low': 0.97, 'close': 1.02, 'volume': 100},
    {'open': 1.02, 'high': 1.03, 'low': 0.99, 'close': 1.01, 'volume': 110},
    {'open': 1.01, 'high': 1.02, 'low': 0.98, 'close': 1.00, 'volume': 120},
    {'open': 1.00, 'high': 1.02, 'low': 0.96, 'close': 0.99, 'volume': 500},
    {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 1.00, 'volume': 150},
    {'open': 1.00, 'high': 1.07, 'low': 1.00, 'close': 1.06, 'volume': 200},
]

df = pd.DataFrame(recs)
print('DF:\n', df)
swings = identify_swings(df, window=1)
print('swings:', swings)
struct = detect_structure(df, swings)
print('structure:', struct)
eq = find_equal_levels(df, swings, atr_multiplier=1.0)
print('equal levels:', eq)

for idx in range(len(df)):
    res = check_liquidity_sweep(df, level_price=0.98, direction='bullish', sweep_idx=idx)
    print('sweep idx', idx, '->', res)

print('done')
