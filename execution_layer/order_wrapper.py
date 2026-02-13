import asyncio
import logging
from typing import Any, Dict


class OrderWrapper:
    """Async-friendly wrapper around a synchronous MT5 engine.

    Usage: ow = OrderWrapper(engine)
           await ow.send_order(symbol, action, volume, sl=..., tp=...)
    """

    def __init__(self, engine):
        self.engine = engine

    async def send_order(self, symbol: str, action: str, volume: float, sl: float = None, tp: float = None, deviation: int = 20) -> Dict[str, Any]:
        loop = asyncio.get_event_loop()
        try:
            # run blocking execute_trade in threadpool
            res = await loop.run_in_executor(None, self.engine.execute_trade, symbol, action, volume, sl, tp, deviation)
            return res
        except Exception as e:
            logging.exception('OrderWrapper.send_order exception for %s %s', symbol, e)
            return {'success': False, 'error': str(e)}
