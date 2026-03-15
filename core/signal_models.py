from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class Signal:
    symbol: str
    direction: str  # 'buy' or 'sell'
    entry_price: float
    sl: float
    tp: float
    confidence_score: float
    setup_type: str = "GENERIC"
    setup_level: Optional[float] = None
    signal_idx: Optional[int] = None
    signal_time: Optional[Any] = None
