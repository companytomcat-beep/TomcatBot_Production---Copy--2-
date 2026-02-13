import sqlite3
import threading
import json
import uuid
from datetime import datetime, date, timezone
from typing import Optional, Dict, Any, List, Union, Tuple

import pandas as pd


class DatabaseManager:
    """Thread-safe SQLite manager for signals, trades and bot logs.

    Usage:
        db = DatabaseManager('bot_state.db')
        db.add_signal({...})
        df = db.to_dataframe('SELECT * FROM trades')
    """

    def __init__(self, db_path: str = "bot_data.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self._create_tables()
        # ensure schema migrations (add new columns if missing)
        self._ensure_schema()

    def _execute(self, sql: str, params: tuple = (), commit: bool = False):
        with self.lock:
            if self.conn is None:
                raise RuntimeError('Database connection is closed')
            cur = self.conn.cursor()
            cur.execute(sql, params)
            if commit:
                self.conn.commit()
            return cur

    def _create_tables(self):
        create_signals = """
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_id TEXT UNIQUE,
            pair TEXT,
            timeframe TEXT,
            side TEXT,
            price REAL,
            timestamp TEXT,
            metadata TEXT,
            confidence REAL,
            factors TEXT
        )
        """

        create_trades = """
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id TEXT UNIQUE,
            signal_id TEXT,
            pair TEXT,
            timeframe TEXT,
            entry_price REAL,
            exit_price REAL,
            status TEXT,
            opened_at TEXT,
            closed_at TEXT,
            profit REAL,
            metadata TEXT
        )
        """

        create_bot_log = """
        CREATE TABLE IF NOT EXISTS bot_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            level TEXT,
            message TEXT,
            timestamp TEXT
        )
        """

        self._execute(create_signals, commit=True)
        self._execute(create_trades, commit=True)
        self._execute(create_bot_log, commit=True)

    def add_signal(self, signal: Dict[str, Any]) -> str:
        """Insert a signal dict into signals table. Returns signal_id."""
        signal_id = signal.get("signal_id") or str(uuid.uuid4())
        pair = signal.get("pair")
        timeframe = signal.get("timeframe")
        side = signal.get("side")
        price = signal.get("price")
        timestamp = signal.get("timestamp") or datetime.now(timezone.utc).isoformat()
        metadata = signal.get("metadata")
        metadata_json = json.dumps(metadata) if metadata is not None else None
        confidence = signal.get('confidence')
        factors = signal.get('factors')
        factors_json = json.dumps(factors) if factors is not None else None

        sql = (
            "INSERT OR REPLACE INTO signals (signal_id, pair, timeframe, side, price, timestamp, metadata, confidence, factors) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        self._execute(sql, (signal_id, pair, timeframe, side, price, timestamp, metadata_json, confidence, factors_json), commit=True)
        return signal_id

    def update_trade_status(
        self,
        trade_id: str,
        status: str,
        exit_price: Optional[float] = None,
        closed_at: Optional[str] = None,
        profit: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
        close_reason: Optional[str] = None,
    ) -> None:
        """Update a trade's status and optional fields."""
        closed_at = closed_at or (datetime.now(timezone.utc).isoformat() if exit_price is not None else None)
        metadata_json = json.dumps(metadata) if metadata is not None else None

        fields = ["status = ?"]
        params: List[Any] = [status]
        if exit_price is not None:
            fields.append("exit_price = ?")
            params.append(exit_price)
        if closed_at is not None:
            fields.append("closed_at = ?")
            params.append(closed_at)
        if profit is not None:
            fields.append("profit = ?")
            params.append(profit)
        if metadata_json is not None:
            fields.append("metadata = ?")
            params.append(metadata_json)

        params.append(trade_id)
        sql = f"UPDATE trades SET {', '.join(fields)} WHERE trade_id = ?"
        self._execute(sql, tuple(params), commit=True)
        # If a close reason was provided, also write to bot_log for traceability
        try:
            if close_reason is not None:
                self.log('INFO', f"TRADE_CLOSED:{trade_id}:{close_reason}")
        except Exception:
            pass

    def get_active_trades(self) -> List[Dict[str, Any]]:
        """Return list of active trades (status open/active)."""
        sql = "SELECT * FROM trades WHERE status IN ('open','active')"
        cur = self._execute(sql)
        rows = cur.fetchall()
        return [dict(r) for r in rows]

    def save_daily_summary(self, for_date: Optional[date] = None, path: Optional[str] = None) -> pd.DataFrame:
        """Aggregate trades for a given date and save summary CSV if path provided.

        `for_date` defaults to today (UTC). Returns a pandas DataFrame.
        """
        if for_date is None:
            for_date = datetime.now(timezone.utc).date()
        day_str = for_date.isoformat()

        sql = (
            "SELECT status, COUNT(*) as count, SUM(CASE WHEN profit IS NOT NULL THEN profit ELSE 0 END) as total_profit "
            "FROM trades WHERE date(closed_at) = ? GROUP BY status"
        )
        cur = self._execute(sql, (day_str,))
        rows = cur.fetchall()
        summary = [dict(r) for r in rows]
        df = pd.DataFrame(summary)

        # Additional aggregates
        agg_sql = "SELECT COUNT(*) as total_trades, SUM(profit) as sum_profit FROM trades WHERE date(closed_at) = ?"
        agg = self._execute(agg_sql, (day_str,)).fetchone()
        totals = {"total_trades": agg[0] or 0, "sum_profit": agg[1] or 0.0}

        # Attach totals as a row if dataframe is empty
        if df.empty:
            df = pd.DataFrame([totals])
        else:
            for k, v in totals.items():
                df.at[0, k] = v

        if path:
            df.to_csv(path, index=False)

        return df

    def to_dataframe(self, query: str, params: Optional[tuple] = None) -> pd.DataFrame:
        """Run an arbitrary SELECT query and return a pandas DataFrame."""
        params = params or ()
        with self.lock:
            df = pd.read_sql_query(query, self.conn, params=params)
        return df

    def get_signals_df(self) -> pd.DataFrame:
        return self.to_dataframe("SELECT * FROM signals ORDER BY timestamp DESC")

    def get_trades_df(self) -> pd.DataFrame:
        return self.to_dataframe("SELECT * FROM trades ORDER BY opened_at DESC")

    def get_logs_df(self) -> pd.DataFrame:
        return self.to_dataframe("SELECT * FROM bot_log ORDER BY timestamp DESC")

    def log(self, level: str, message: str) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        sql = "INSERT INTO bot_log (level, message, timestamp) VALUES (?, ?, ?)"
        self._execute(sql, (level, message, ts), commit=True)

    def add_trade(self, trade: Dict[str, Any]) -> str:
        """Insert a trade dict into trades table. Returns trade_id."""
        trade_id = trade.get("trade_id") or str(uuid.uuid4())
        signal_id = trade.get("signal_id")
        pair = trade.get("pair") or trade.get("symbol")
        timeframe = trade.get("timeframe")
        entry_price = trade.get("entry_price") or trade.get("entry")
        exit_price = trade.get("exit_price")
        status = trade.get("status") or 'open'
        opened_at = trade.get("opened_at") or datetime.now(timezone.utc).isoformat()
        closed_at = trade.get("closed_at")
        profit = trade.get("profit")
        metadata = trade.get("metadata")
        metadata_json = json.dumps(metadata) if metadata is not None else None

        sql = (
            "INSERT OR REPLACE INTO trades (trade_id, signal_id, pair, timeframe, entry_price, exit_price, status, opened_at, closed_at, profit, metadata) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        self._execute(sql, (trade_id, signal_id, pair, timeframe, entry_price, exit_price, status, opened_at, closed_at, profit, metadata_json), commit=True)
        return trade_id

    def _ensure_schema(self):
        """Ensure additional columns exist (migrations)."""
        try:
            cur = self._execute("PRAGMA table_info(signals)")
            cols = [r['name'] for r in cur.fetchall()]
            if 'confidence' not in cols:
                try:
                    self._execute("ALTER TABLE signals ADD COLUMN confidence REAL", commit=True)
                except Exception:
                    pass
            if 'factors' not in cols:
                try:
                    self._execute("ALTER TABLE signals ADD COLUMN factors TEXT", commit=True)
                except Exception:
                    pass
        except Exception:
            pass

    def close(self) -> None:
        with self.lock:
            if self.conn is None:
                return
            try:
                # write a final log entry that DB is closing
                try:
                    cur = self.conn.cursor()
                    cur.execute(
                        "INSERT INTO bot_log (level, message, timestamp) VALUES (?, ?, ?)",
                        ('INFO', 'DB_CLOSED', datetime.now(timezone.utc).isoformat())
                    )
                except Exception:
                    # fallback to log method if possible
                    try:
                        self.log('INFO', 'DB_CLOSED')
                    except Exception:
                        pass
                self.conn.commit()
            finally:
                self.conn.close()
                self.conn = None
