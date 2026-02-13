import sqlite3
from typing import Dict, List, Optional, Any
import os
import logging
import json
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

DB_SCHEMA = '''
CREATE TABLE IF NOT EXISTS open_trades (
    ticket TEXT PRIMARY KEY,
    symbol TEXT,
    entry REAL,
    sl REAL,
    tp REAL,
    volume REAL,
    reason TEXT,
    status TEXT,
    metadata TEXT,
    partial_taken INTEGER DEFAULT 0,
    opened_at TEXT
);
'''


class StateManager:
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bot_state.db')
        self.db_path = os.path.abspath(db_path)
        self._conn = None
        self._ensure_db()

    def _ensure_db(self):
        try:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            cur = self._conn.cursor()
            cur.executescript(DB_SCHEMA)
            self._conn.commit()
        except Exception:
            logger.exception('Failed to initialize state DB')

    def save_open_trade(self, trade: Dict[str, Any]) -> bool:
        try:
            metadata_val = trade.get('metadata')
            if metadata_val is not None and not isinstance(metadata_val, str):
                try:
                    metadata_val = json.dumps(metadata_val)
                except Exception:
                    metadata_val = str(metadata_val)
            cur = self._conn.cursor()
            cur.execute(
                'REPLACE INTO open_trades(ticket,symbol,entry,sl,tp,volume,reason,status,metadata,partial_taken,opened_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (
                    str(trade.get('ticket') or trade.get('position_ticket') or trade.get('trade_id')),
                    trade.get('symbol'),
                    trade.get('entry'),
                    trade.get('sl'),
                    trade.get('tp'),
                    trade.get('volume'),
                    trade.get('reason'),
                    trade.get('status') or 'open',
                    metadata_val,
                    1 if trade.get('partial_taken') else 0,
                    trade.get('opened_at') or datetime.now(timezone.utc).isoformat()
                )
            )
            self._conn.commit()
            return True
        except Exception:
            logger.exception('Failed to save open trade to state DB')
            return False

    def remove_trade(self, ticket: str) -> bool:
        try:
            cur = self._conn.cursor()
            cur.execute('DELETE FROM open_trades WHERE ticket=?', (str(ticket),))
            self._conn.commit()
            return True
        except Exception:
            logger.exception('Failed to remove trade %s from state DB', ticket)
            return False

    def get_open_trades(self) -> List[Dict[str, Any]]:
        try:
            cur = self._conn.cursor()
            cur.execute('SELECT ticket,symbol,entry,sl,tp,volume,reason,status,metadata,partial_taken,opened_at FROM open_trades')
            rows = cur.fetchall()
            res = []
            for r in rows:
                metadata = r[8]
                if isinstance(metadata, str):
                    try:
                        metadata = json.loads(metadata)
                    except Exception:
                        pass
                res.append({
                    'ticket': r[0],
                    'symbol': r[1],
                    'entry': r[2],
                    'sl': r[3],
                    'tp': r[4],
                    'volume': r[5],
                    'reason': r[6],
                    'status': r[7],
                    'metadata': metadata,
                    'partial_taken': bool(r[9]) if r[9] is not None else False,
                    'opened_at': r[10]
                })
            return res
        except Exception:
            logger.exception('Failed to read open trades from state DB')
            return []

    def update_trade(self, ticket: str, **updates) -> bool:
        try:
            allowed = ['entry', 'sl', 'tp', 'volume', 'reason', 'status', 'metadata']
            # allow partial_taken update
            if 'partial_taken' in updates:
                allowed.append('partial_taken')
            sets = []
            vals = []
            for k, v in updates.items():
                if k in allowed:
                    if k == 'metadata' and v is not None and not isinstance(v, str):
                        try:
                            v = json.dumps(v)
                        except Exception:
                            v = str(v)
                    if k == 'partial_taken':
                        v = 1 if bool(v) else 0
                    sets.append(f"{k}=?")
                    vals.append(v)
            if not sets:
                return False
            vals.append(str(ticket))
            cur = self._conn.cursor()
            cur.execute(f"UPDATE open_trades SET {', '.join(sets)} WHERE ticket=?", vals)
            self._conn.commit()
            return True
        except Exception:
            logger.exception('Failed to update trade %s in state DB', ticket)
            return False


_state_manager_singleton: Optional[StateManager] = None


def get_state_manager(db_path: Optional[str] = None) -> StateManager:
    global _state_manager_singleton
    if _state_manager_singleton is None:
        _state_manager_singleton = StateManager(db_path=db_path)
    return _state_manager_singleton
