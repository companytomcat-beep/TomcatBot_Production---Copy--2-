import pandas as pd
import numpy as np
from ai_engine import AIProbabilityEngine

engine=AIProbabilityEngine()
engine._in_session=lambda now=None: True
n=150
base=np.linspace(1.0,1.0+0.001,n)
high=base+0.5
low=base-0.5
close=base
df=pd.DataFrame({'high':high,'low':low,'close':close})
factors={'trend_h4':'bull','trend_h1':'bull','sweep_score':1.0,'dxy':-1.0,'distance_to_fvg':0.1,'atr':1.0}
md_full = {'trends': {'H4': factors.get('trend_h4'), 'H1': factors.get('trend_h1')}, 'signal_dir': 'BUY', 'atr': factors.get('atr'), 'distance_to_fvg': factors.get('distance_to_fvg'), 'dxy': factors.get('dxy'), 'sweep_score': factors.get('sweep_score'), 'df_m15': df, 'current_atr': 1.0}
md_low = dict(md_full)
md_low['current_atr'] = 0.2
print('prob_full=', engine.calculate_probability(market_data=md_full))
print('prob_low=', engine.calculate_probability(market_data=md_low))
print('explain_full=', engine.explain(md_full, signal_side='buy', df_m15=df, current_atr=1.0))
print('explain_low=', engine.explain(md_low, signal_side='buy', df_m15=df, current_atr=0.2))
