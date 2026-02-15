import os
import logging
import pandas as pd
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Any, Dict, List, Optional


class NullEngine:
    """Null object for MetaTraderEngine — returns safe defaults and no-ops."""
    connected = False

    def fetch_all_data(self, symbols: List[str]):
        res = {}
        for s in symbols:
            res[s] = {'H4': pd.DataFrame(), 'H1': pd.DataFrame(), 'M15': pd.DataFrame()}
        res['DXY'] = {'H1': pd.DataFrame()}
        return res

    def get_market_context(self, symbol: str) -> Dict[str, Any]:
        return {}

    def get_recent_high_impact_events(self, window_minutes: int = 30) -> List[Dict[str, Any]]:
        return []

    def get_account_balance(self) -> Optional[float]:
        return None

    def get_cached(self, symbol: str, timeframe: str):
        return pd.DataFrame()

    def get_symbol_point(self, symbol: str) -> Optional[float]:
        return None

    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        return {'volume_min': None, 'volume_step': None, 'volume_max': None, 'digits': None, 'contract_size': None, 'tick_value': None}

    def normalize_volume(self, symbol: str, raw_volume: float) -> Optional[float]:
        return None

    def check_open_positions(self, symbol: str) -> bool:
        return False

    def get_open_positions(self, symbol: str = None) -> List[Dict[str, Any]]:
        return []

    def check_open_position_side(self, symbol: str, action: str) -> bool:
        return False

    def execute_trade(self, symbol: str, action: str, volume: float, sl=None, tp=None, deviation=20) -> Dict[str, Any]:
        return {'success': False, 'error': 'NullEngine: no trading'}

    def modify_position(self, position_ticket: int, sl=None, tp=None, deviation=20) -> Dict[str, Any]:
        return {'success': False, 'error': 'NullEngine: no trading'}

    def close_position(self, position_ticket: int, symbol: str, volume=None, position_type=None, deviation=20) -> Dict[str, Any]:
        return {'success': False, 'error': 'NullEngine: no trading'}

    def shutdown(self) -> None:
        return None


class NullDatabase:
    """Null object for DatabaseManager — no-op persistence with safe return types."""
    def get_logs_df(self) -> pd.DataFrame:
        return pd.DataFrame(columns=['message'])

    def log(self, level: str, message: str) -> None:
        return None

    def get_trades_df(self) -> pd.DataFrame:
        return pd.DataFrame(columns=['status', 'metadata', 'pair', 'entry_price', 'trade_id', 'opened_at'])

    def add_signal(self, row: Dict[str, Any]) -> bool:
        return True

    def add_trade(self, trade: Dict[str, Any]) -> bool:
        return True

    def update_trade_status(self, trade_id: str, status: str, **kwargs) -> bool:
        return True

    def close(self) -> None:
        return None


class TehranFormatter(logging.Formatter):
    def __init__(self, fmt=None, datefmt=None, tz=ZoneInfo('Asia/Tehran')):
        super().__init__(fmt=fmt, datefmt=datefmt)
        self.tz = tz

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=self.tz)
        if datefmt:
            return dt.strftime(datefmt)
        return dt.isoformat()
