from typing import Dict, Any, List, Optional
import logging
import json
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


def append_signal_row(db, row: Dict[str, Any]) -> None:
    try:
        if db:
            db.add_signal({
                'signal_id': row.get('signal_id'),
                'pair': row.get('symbol'),
                'timeframe': row.get('timeframe') or 'M15',
                'side': row.get('type'),
                'price': row.get('price'),
                'timestamp': row.get('timestamp'),
                'metadata': {
                    'reason': row.get('reason'),
                    'tg_msg_id': row.get('tg_msg_id'),
                    'status': row.get('status')
                },
                'confidence': row.get('confidence'),
                'factors': row.get('factors')
            })
    except Exception:
        logger.exception('Failed to append signal row')


def add_trade_record(db, trade: Dict[str, Any]) -> bool:
    try:
        if db:
            metadata = trade.get('metadata') or {}
            exec_info = trade.get('exec')
            if exec_info:
                try:
                    if isinstance(metadata, dict):
                        metadata['exec'] = exec_info
                    else:
                        metadata = {'exec': exec_info}
                except Exception:
                    pass
            trade['metadata'] = metadata
            res = db.add_trade(trade)
            return bool(res)
    except Exception:
        logger.exception('Failed to add trade record')
    return False


def update_signal_status(db, signal_id: str, updates: Dict[str, Any]) -> bool:
    try:
        if db:
            status_val = updates.get('status')
            status_str = str(status_val) if status_val is not None else ''
            res = db.update_trade_status(
                signal_id,
                status_str,
                exit_price=updates.get('closed_price') or updates.get('exit_price'),
                closed_at=updates.get('closed_timestamp') or updates.get('closed_at'),
                profit=updates.get('profit'),
                metadata=updates.get('metadata'),
                close_reason=updates.get('close_reason')
            )
            return bool(res)
    except Exception:
        logger.exception('Failed to update signal status')
    return False


def load_open_signals(db) -> List[Dict[str, Any]]:
    res = []
    if db is None:
        return res
    try:
        df = db.get_trades_df()
        if df is None or df.empty:
            return res
        for _, row in df.iterrows():
            status = str(row.get('status', '')).lower()
            if status in ('open', 'active'):
                try:
                    metadata = row.get('metadata')
                    sig_type = None
                    try:
                        if metadata:
                            if isinstance(metadata, (str, bytes, bytearray)):
                                parsed = json.loads(metadata)
                            elif isinstance(metadata, dict):
                                parsed = metadata
                            else:
                                parsed = None
                            if isinstance(parsed, dict):
                                sig_type = parsed.get('type')
                    except Exception:
                        sig_type = None

                    active = {
                        'symbol': row.get('pair'),
                        'type': sig_type,
                        'entry': float(row.get('entry_price')) if row.get('entry_price') is not None else None,
                        'sl': None,
                        'tp': None,
                        'signal_id': row.get('trade_id'),
                        'tg_msg_id': None,
                        'timestamp': row.get('opened_at')
                    }
                    res.append(active)
                except Exception:
                    continue
    except Exception:
        logger.exception('Failed to load open signals')
    return res
