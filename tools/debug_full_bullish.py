import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pandas as pd
from analytic_layers.structure_analyzer import identify_swings, detect_structure
from analytic_layers.liquidity_finder import find_equal_levels
from analytic_layers import gap_engine
from signal_layers.sweep_detector import check_liquidity_sweep, volume_confirmation
from signal_layers.entry_validator import calculate_displacement_velocity
from ai_engine.scoring_matrix import apply_contextual_scoring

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
from core.config_loader import config
loader = config
loader._data = {
    'mt5': {},
    'risk': {'max_lot_cap': 100.0, 'min_stop_points': 10, 'risk_percent': 1.0},
    'symbols': ['TEST'],
    'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0, 24]}},
    'ai': {'dxy_bias': 'Bearish'}
}
loader._loaded = True

swings = identify_swings(df)
print('swings:', swings)
struct = detect_structure(df, swings)
print('structure:', struct)

eq = find_equal_levels(df, swings)
print('equal levels:', eq)

try:
    fvg = gap_engine.detect_fvg(df)
except Exception:
    fvg = []
print('fvg:', fvg)

# scan eqls
candidates = []
for eql in eq.get('eql', []):
    indices = eql.get('indices') or []
    eql_idx = int(max(indices)) if indices else None
    print('\nEQL:', eql, 'eql_idx=', eql_idx)
    if eql_idx is None:
        continue
    sweep = check_liquidity_sweep(df, eql['price'], 'bearish', eql_idx)
    print(' sweep:', sweep)
    if not sweep['swept']:
        continue
    score = 40
    if sweep['volume_confirmed']:
        score += 20
    vel = calculate_displacement_velocity(df, eql_idx, return_idx=sweep.get('return_idx', None))
    print(' vel:', vel)
    if vel.get('displacement'):
        score += 25
    if any(f.get('type') == 'bullish' and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < eql_idx < f.get('to_idx')) for f in fvg):
        score += 15
    print(' raw technical score:', score)
    ctx = apply_contextual_scoring(score, 'TEST', 'buy')
    print(' ctx:', ctx)
    candidates.append((eql_idx, score, ctx))

# fallback recent lows
print('\nFallback scan')
for i in range(max(0, len(df) - 8), len(df)):
    lvl = float(df['low'].iat[i])
    fb_price = lvl * 1.01
    s = check_liquidity_sweep(df, fb_price, 'bearish', i)
    print(' idx', i, 'fb_price', fb_price, 'sweep', s)
    if not s['swept']:
        continue
    score = 40
    if s['volume_confirmed']:
        score += 20
    vel = calculate_displacement_velocity(df, i, return_idx=s.get('return_idx', None))
    print(' vel:', vel)
    if vel.get('displacement'):
        score += 25
    if any(f.get('type') == 'bullish' and (f.get('from_idx') is not None and f.get('to_idx') is not None and f.get('from_idx') < i < f.get('to_idx')) for f in fvg):
        score += 15
    print(' raw technical score:', score)
    ctx = apply_contextual_scoring(score, 'TEST', 'buy')
    print(' ctx:', ctx)
    candidates.append((i, score, ctx))

print('\nCandidates summary:', candidates)
print('\nDone')
