import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from core import config_loader

logger = logging.getLogger(__name__)


def execute_dry_order(signal: Any, risk_output: Dict[str, Any], context_score: Optional[float] = None, db: Optional[Any] = None, state_mgr: Optional[Any] = None) -> Dict[str, Any]:
    """Simulate an order execution without calling MT5.

    - `signal`: dataclass or dict with attributes `symbol`, `direction`, `entry_price`, `sl`, `tp`, `confidence_score`
    - `risk_output`: result from risk calculation (dict containing 'volume' or None)
    - `context_score`: optional AI/context final score
    - `db`: optional DatabaseManager instance; if provided, a trade row with status 'simulated' will be inserted
    - `state_mgr`: optional StateManager instance; if provided, a simulated open trade will be persisted via `save_open_trade`

    Returns a structured result dict.
    
    NOTE: DB and state_mgr are OPTIONAL. Dry-run can proceed without persistence.
    """
    try:
        sim_id = f"sim-{uuid.uuid4()}"
        ts = datetime.now(timezone.utc).isoformat()
        payload = {
            'sim_id': sim_id,
            'timestamp': ts,
            'symbol': getattr(signal, 'symbol', signal.get('symbol') if isinstance(signal, dict) else None),
            'direction': getattr(signal, 'direction', signal.get('direction') if isinstance(signal, dict) else None),
            'entry_price': float(getattr(signal, 'entry_price', signal.get('entry_price') if isinstance(signal, dict) else None) or getattr(signal, 'entry', None) or 0.0),
            'sl': float(getattr(signal, 'sl', signal.get('sl') if isinstance(signal, dict) else None) or 0.0),
            'tp': float(getattr(signal, 'tp', signal.get('tp') if isinstance(signal, dict) else None) or 0.0),
            'confidence_score': float(getattr(signal, 'confidence_score', signal.get('confidence_score') if isinstance(signal, dict) else None) or getattr(signal, 'confidence', None) or 0.0),
            'context_score': float(context_score) if context_score is not None else None,
            'risk': risk_output,
        }

        logger.info('[DRY_ORDER] Simulated Order Payload: %s', payload)

        # Persist to DatabaseManager as a simulated trade (if available)
        if db is not None:
            try:
                try:
                    cfg = config_loader.config.load() or {}
                    tf_cfg = config_loader.resolve_timeframes(cfg)
                    trade_tf = str(tf_cfg.get("trend_tf") or "H4").upper()
                except Exception:
                    trade_tf = "H4"
                trade_row = {
                    'trade_id': sim_id,
                    'signal_id': None,
                    'pair': payload['symbol'],
                    'timeframe': trade_tf,
                    'entry_price': payload['entry_price'],
                    'status': 'simulated',
                    'opened_at': ts,
                    'metadata': {
                        'sim': True,
                        'confidence': payload['confidence_score'],
                        'context_score': payload['context_score'],
                        'risk': payload['risk']
                    }
                }
                try:
                    db.add_trade(trade_row)
                    logger.info('[DRY_ORDER] Persisted simulated trade %s to DB', sim_id)
                except Exception:
                    logger.exception('Failed to persist simulated trade to DB')
            except Exception:
                logger.exception('DB persistence branch failed in dry executor')

        # Optionally persist to state DB (open_trades) for recovery simulation
        if state_mgr is not None:
            try:
                try:
                    state_mgr.save_open_trade({
                        'ticket': sim_id,
                        'symbol': payload['symbol'],
                        'entry': payload['entry_price'],
                        'sl': payload['sl'],
                        'tp': payload['tp'],
                        'volume': risk_output.get('volume') if isinstance(risk_output, dict) else None,
                        'reason': 'dry-run',
                        'status': 'simulated',
                        'metadata': str({'context_score': payload['context_score'], 'confidence': payload['confidence_score']}),
                        'partial_taken': 0,
                        'opened_at': ts
                    })
                    logger.info('[DRY_ORDER] Persisted simulated open trade %s to state DB', sim_id)
                except Exception:
                    logger.exception('Failed to persist simulated trade to state DB')
            except Exception:
                logger.exception('State DB branch failed in dry executor')

        return {'sim_id': sim_id, 'timestamp': ts, 'ok': True, 'payload': payload}
    except Exception as e:
        logger.exception('execute_dry_order failed: %s', e)
        return {'sim_id': None, 'ok': False, 'error': str(e)}
