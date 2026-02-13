# Minimal MetaTrader5 stub for Pylance/pyright
from typing import Any, Optional, Sequence, Tuple

# Timeframe constants
TIMEFRAME_M15: int
TIMEFRAME_H1: int
TIMEFRAME_H4: int
TIMEFRAME_D1: int

# Order types / actions / retcodes
ORDER_TYPE_BUY: int
ORDER_TYPE_SELL: int
TRADE_ACTION_DEAL: int
TRADE_ACTION_SLTP: int
TRADE_RETCODE_DONE: int
TRADE_RETCODE_PLACED: int


def initialize(*args: Any, **kwargs: Any) -> Any: ...

def shutdown() -> None: ...

def last_error() -> Any: ...

def account_info() -> Any: ...

def symbol_info(symbol: str) -> Any: ...

def symbol_info_tick(symbol: str) -> Any: ...

def copy_rates_from_pos(symbol: str, timeframe: int, start_pos: int, count: int) -> Any: ...

def positions_get(symbol: Optional[str] = None) -> Any: ...

def order_send(request: Any) -> Any: ...

def positions_get(symbol: str = ...) -> Any: ...

# place any additional helpers used by the code

class _Result: ...


# Allow attribute access on returned objects
AnyObject = Any
