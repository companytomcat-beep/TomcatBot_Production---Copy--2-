import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pandas as pd
from analytic_layers.structure_analyzer import identify_swings, detect_structure
from analytic_layers.liquidity_finder import find_equal_levels
from analytic_layers import gap_engine
from signal_layers.sweep_detector import check_liquidity_sweep
from signal_layers.entry_validator import calculate_displacement_velocity

recs = [
    {'open': 1.02, 'high': 1.03, 'low': 1.00, 'close': 1.01, 'volume': 100},
    {'open': 1.01, 'high': 1.02, 'low': 0.95, 'close': 1.00, 'volume': 110},
    {'open': 1.00, 'high': 1.01, 'low': 0.93, 'close': 0.99, 'volume': 120},
    {'open': 0.99, 'high': 1.08, 'low': 0.99, 'close': 1.06, 'volume': 130},
    {'open': 1.06, 'high': 1.09, 'low': 1.05, 'close': 1.08, 'volume': 140},
]

df = pd.DataFrame(recs)
print('DF:\n', df)

swings = identify_swings(df)
print('swings:', swings)
struct = detect_structure(df, swings)
print('structure:', struct)

eq = find_equal_levels(df, swings)
print('equal levels:', eq)

try:
    fvg = gap_engine.detect_fvg(df)
except Exception as e:
    fvg = []
print('fvg:', fvg)

for eql in eq.get('eql', []):
    indices = eql.get('indices') or []
    if not indices:
        continue
    eql_idx = int(max(indices))
    print('\nEQL group:', eql, 'using idx', eql_idx)
    sweep = check_liquidity_sweep(df, eql['price'], 'bearish', eql_idx)
    print('sweep:', sweep)
    vel = calculate_displacement_velocity(df, eql_idx, return_idx=sweep.get('return_idx', None))
    print('velocity:', vel)

print('\nFallback scanning recent lows:')
fallback = []
for i in range(max(0, len(df) - 8), len(df)):
    try:
        lvl = float(df['low'].iat[i])
    except Exception:
        continue
    fallback.append({'indices': [i], 'price': lvl * 1.01})
print(fallback)
for fb in fallback:
    i = int(max(fb['indices']))
    print('\nFallback level idx', i, 'price', fb['price'])
    s = check_liquidity_sweep(df, fb['price'], 'bearish', i)
    print('sweep:', s)
    v = calculate_displacement_velocity(df, i, return_idx=s.get('return_idx', None))
    print('velocity:', v)

print('\nDone')
