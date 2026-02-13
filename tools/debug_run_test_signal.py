import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pandas as pd
from core.config_loader import config
from signal_layers.signal_generator import generate_signals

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
    'strategy': {'atr_window': 14, 'swing_window': 1, 'session_times': {'london': [0, 24], 'ny': [0, 24]}},
    'ai': {'dxy_bias': 'Bearish'}
}
loader._loaded = True
sigs = generate_signals('TEST', df)
print('Signals:', sigs)
if sigs:
    for s in sigs:
        print('Signal:', s, s.confidence_score)
