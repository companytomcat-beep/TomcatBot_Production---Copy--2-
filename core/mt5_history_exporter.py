from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

import pandas as pd

from core.exception_hygiene import record_exception

logger = logging.getLogger(__name__)

DEFAULT_DEAL_FIELDS: List[str] = [
    "ticket",
    "order",
    "time",
    "time_msc",
    "type",
    "entry",
    "magic",
    "position_id",
    "reason",
    "volume",
    "price",
    "commission",
    "swap",
    "profit",
    "fee",
    "symbol",
    "comment",
    "external_id",
]

DEFAULT_ORDER_FIELDS: List[str] = [
    "ticket",
    "time_setup",
    "time_setup_msc",
    "time_done",
    "time_done_msc",
    "time_expiration",
    "type",
    "type_time",
    "type_filling",
    "state",
    "magic",
    "position_id",
    "position_by_id",
    "reason",
    "volume_initial",
    "volume_current",
    "price_open",
    "sl",
    "tp",
    "price_current",
    "price_stoplimit",
    "symbol",
    "comment",
    "external_id",
]


class MT5HistoryExporter:
    """Periodically export full MT5 account history to CSV without dropping fields."""

    def __init__(
        self,
        engine: Any,
        *,
        output_dir: str = "runtime/mt5_history",
        interval_sec: float = 60.0,
        stop_event: Optional[threading.Event] = None,
        export_positions_snapshot: bool = True,
    ) -> None:
        self.engine = engine
        self.interval_sec = max(10.0, float(interval_sec or 60.0))
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.export_positions_snapshot = bool(export_positions_snapshot)

        project_root = Path(__file__).resolve().parent.parent
        out_path = Path(output_dir)
        if not out_path.is_absolute():
            out_path = project_root / out_path
        self.output_dir = out_path.resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.deals_csv_path = self.output_dir / "mt5_deals_history.csv"
        self.orders_csv_path = self.output_dir / "mt5_orders_history.csv"
        self.positions_csv_path = self.output_dir / "mt5_open_positions_latest.csv"
        self.state_path = self.output_dir / "mt5_history_export_state.json"
        self._thread: Optional[threading.Thread] = None

    def start(self) -> bool:
        try:
            if self._thread is not None and self._thread.is_alive():
                return True
            self._thread = threading.Thread(
                target=self._loop,
                name="mt5_history_exporter",
                daemon=True,
            )
            self._thread.start()
            return True
        except Exception:
            record_exception(
                "core.mt5_history_exporter.MT5HistoryExporter.start",
                operation="start_thread",
                logger=logger,
                recoverable=True,
            )
            return False

    def sync_once(self) -> Dict[str, Any]:
        now_utc = datetime.now(timezone.utc)
        state = self._read_state()
        deals_from = self._resolve_cursor_datetime(state.get("last_deal_time_msc"))
        orders_from = self._resolve_cursor_datetime(state.get("last_order_time_msc"))

        deals_rows = list(self.engine.get_history_deals(deals_from, now_utc) or [])
        orders_rows = list(self.engine.get_history_orders(orders_from, now_utc) or [])

        deals_df = self._upsert_rows(
            self.deals_csv_path,
            deals_rows,
            key_columns=["ticket"],
            default_fields=DEFAULT_DEAL_FIELDS,
            sort_candidates=["time_msc", "time", "ticket"],
        )
        orders_df = self._upsert_rows(
            self.orders_csv_path,
            orders_rows,
            key_columns=["ticket"],
            default_fields=DEFAULT_ORDER_FIELDS,
            sort_candidates=["time_done_msc", "time_setup_msc", "time_done", "time_setup", "ticket"],
        )

        positions_count = 0
        if self.export_positions_snapshot and hasattr(self.engine, "get_open_positions_full"):
            positions_rows = list(self.engine.get_open_positions_full() or [])
            positions_count = len(positions_rows)
            self._write_snapshot(self.positions_csv_path, positions_rows)

        state["last_deal_time_msc"] = self._resolve_max_msc(
            deals_df,
            fallback=state.get("last_deal_time_msc"),
            candidates=["time_msc"],
        )
        state["last_order_time_msc"] = self._resolve_max_msc(
            orders_df,
            fallback=state.get("last_order_time_msc"),
            candidates=["time_done_msc", "time_setup_msc"],
        )
        state["last_exported_at_utc"] = now_utc.isoformat()
        self._write_state(state)

        summary = {
            "deals_rows_fetched": len(deals_rows),
            "orders_rows_fetched": len(orders_rows),
            "deals_csv": str(self.deals_csv_path),
            "orders_csv": str(self.orders_csv_path),
            "positions_rows": int(positions_count),
            "positions_csv": str(self.positions_csv_path),
        }
        logger.info(
            "MT5 history export sync complete: deals=%d orders=%d positions=%d out=%s",
            len(deals_rows),
            len(orders_rows),
            positions_count,
            str(self.output_dir),
        )
        return summary

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.sync_once()
            except Exception:
                record_exception(
                    "core.mt5_history_exporter.MT5HistoryExporter._loop",
                    operation="sync_once",
                    logger=logger,
                    recoverable=True,
                )
            if self.stop_event.wait(self.interval_sec):
                break

    def _resolve_cursor_datetime(self, last_msc: Any) -> datetime:
        if last_msc is None:
            return datetime(2000, 1, 1, tzinfo=timezone.utc)
        try:
            msc = int(last_msc)
            return datetime.fromtimestamp(max(0, msc - 5000) / 1000.0, tz=timezone.utc)
        except Exception:
            return datetime(2000, 1, 1, tzinfo=timezone.utc)

    def _read_state(self) -> Dict[str, Any]:
        try:
            if not self.state_path.exists():
                return {}
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception:
            record_exception(
                "core.mt5_history_exporter.MT5HistoryExporter._read_state",
                operation="read_state",
                logger=logger,
                recoverable=True,
            )
            return {}

    def _write_state(self, state: Dict[str, Any]) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(
                json.dumps(state, ensure_ascii=True, indent=2),
                encoding="utf-8",
            )
        except Exception:
            record_exception(
                "core.mt5_history_exporter.MT5HistoryExporter._write_state",
                operation="write_state",
                logger=logger,
                recoverable=True,
            )

    def _read_existing_csv(self, path: Path) -> pd.DataFrame:
        try:
            if not path.exists():
                return pd.DataFrame()
            return pd.read_csv(path, dtype=object, keep_default_na=False)
        except Exception:
            record_exception(
                "core.mt5_history_exporter.MT5HistoryExporter._read_existing_csv",
                operation="read_csv",
                logger=logger,
                recoverable=True,
                extra={"path": str(path)},
            )
            return pd.DataFrame()

    def _rows_to_df(self, rows: Iterable[Dict[str, Any]], default_fields: Sequence[str]) -> pd.DataFrame:
        data = [dict(r or {}) for r in list(rows or [])]
        if not data:
            return pd.DataFrame(columns=list(default_fields))
        df = pd.DataFrame(data)
        return df

    def _ordered_columns(
        self,
        *column_sets: Sequence[str],
    ) -> List[str]:
        ordered: List[str] = []
        seen = set()
        for cols in column_sets:
            for col in list(cols or []):
                key = str(col)
                if key not in seen:
                    seen.add(key)
                    ordered.append(key)
        return ordered

    def _upsert_rows(
        self,
        path: Path,
        rows: Iterable[Dict[str, Any]],
        *,
        key_columns: Sequence[str],
        default_fields: Sequence[str],
        sort_candidates: Sequence[str],
    ) -> pd.DataFrame:
        existing = self._read_existing_csv(path)
        incoming = self._rows_to_df(rows, default_fields)
        cols = self._ordered_columns(default_fields, existing.columns.tolist(), incoming.columns.tolist())

        if existing.empty and incoming.empty:
            out = pd.DataFrame(columns=cols)
            out.to_csv(path, index=False, encoding="utf-8")
            return out

        for df in (existing, incoming):
            for col in cols:
                if col not in df.columns:
                    df[col] = ""

        out = pd.concat([existing[cols], incoming[cols]], ignore_index=True)
        out = out.where(pd.notna(out), "")

        dedup_cols = [c for c in key_columns if c in out.columns]
        if dedup_cols:
            for col in dedup_cols:
                out[col] = out[col].astype(str)
            out = out.drop_duplicates(subset=dedup_cols, keep="last")

        sort_cols = [c for c in sort_candidates if c in out.columns]
        if sort_cols:
            out = out.sort_values(by=sort_cols, kind="stable")

        out.to_csv(path, index=False, encoding="utf-8")
        return out

    def _write_snapshot(self, path: Path, rows: Iterable[Dict[str, Any]]) -> None:
        df = self._rows_to_df(rows, [])
        if df.empty:
            pd.DataFrame().to_csv(path, index=False, encoding="utf-8")
            return
        df = df.where(pd.notna(df), "")
        df.to_csv(path, index=False, encoding="utf-8")

    def _resolve_max_msc(
        self,
        df: pd.DataFrame,
        *,
        fallback: Any,
        candidates: Sequence[str],
    ) -> Any:
        if df is None or df.empty:
            return fallback
        best: Optional[int] = None
        for col in candidates:
            if col not in df.columns:
                continue
            for raw in df[col].tolist():
                try:
                    val = int(raw)
                except Exception:
                    continue
                if best is None or val > best:
                    best = val
        return best if best is not None else fallback
