import os, sys
sys.path.insert(0, os.getcwd())
import pandas as pd
from analytic_layers.structure_analyzer import identify_swings, detect_structure
from analytic_layers.liquidity_finder import find_equal_levels
from signal_layers.sweep_detector import check_liquidity_sweep
from signal_layers.signal_generator import generate_signals
from core.config_loader import config

recs = [
    {'open': 0.98, 'high': 1.05, 'low': 0.97, 'close': 1.02, 'volume': 100},
    {'open': 1.02, 'high': 1.03, 'low': 0.99, 'close': 1.01, 'volume': 110},
    {'open': 1.01, 'high': 1.02, 'low': 0.98, 'close': 1.00, 'volume': 120},
    {'open': 1.00, 'high': 1.02, 'low': 0.96, 'close': 0.99, 'volume': 500},
    {'open': 0.99, 'high': 1.01, 'low': 0.98, 'close': 1.00, 'volume': 150},
    {'open': 1.00, 'high': 1.07, 'low': 1.00, 'close': 1.06, 'volume': 200},
]

df = pd.DataFrame(recs)
loader = config
loader._data = {
    'mt5': {},
    'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
    'symbols': ['TEST'],
    'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0, 24]}}
}
loader._loaded = True

swings = identify_swings(df, window=1)
print('swings:', swings)
struct = detect_structure(df, swings)
print('structure:', struct)
eq = find_equal_levels(df, swings, atr_multiplier=1.0)
print('equal levels:', eq)

for group in eq.get('eql', []):
    print('checking eql group:', group)
    level = group['price']
    for idx in range(len(df)):
        r = check_liquidity_sweep(df, level_price=level, direction='bullish', sweep_idx=idx)
        if r.get('swept'):
            print('sweep found idx', idx, r)
    # explicit check at idx=3
    print('explicit sweep check at idx=3 (bearish):', check_liquidity_sweep(df, level_price=0.965, direction='bearish', sweep_idx=3))

print('generate_signals:', generate_signals('TEST', df))
