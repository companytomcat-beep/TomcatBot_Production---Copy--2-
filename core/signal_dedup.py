"""Signal-layer de-duplication and setup invalidation helpers."""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


DEDUP_REASON_COOLDOWN = "COOLDOWN_ACTIVE"
INVALIDATION_REASON_MOVE_AWAY = "PRICE_MOVED_AWAY"
INVALIDATION_REASON_OPPOSITE_TREND = "OPPOSITE_TREND_BREAK"


def atr_from_frame(df: Optional[pd.DataFrame], period: int = 14) -> float:
    """Return a causal ATR estimate from available bars."""
    try:
        if df is None or df.empty:
            return 0.0
        high = pd.to_numeric(df.get("high"), errors="coerce")
        low = pd.to_numeric(df.get("low"), errors="coerce")
        close = pd.to_numeric(df.get("close"), errors="coerce")
        if high is None or low is None or close is None:
            return 0.0
        prev = close.shift(1)
        tr = pd.concat(
            [
                (high - low).abs(),
                (high - prev).abs(),
                (low - prev).abs(),
            ],
            axis=1,
        ).max(axis=1)
        atr = tr.rolling(window=max(2, int(period)), min_periods=1).mean()
        if atr.empty:
            return 0.0
        val = float(atr.iloc[-1])
        return val if math.isfinite(val) and val > 0 else 0.0
    except Exception:
        return 0.0


def _safe_float(v: Any) -> Optional[float]:
    try:
        f = float(v)
        if math.isfinite(f):
            return f
    except Exception:
        pass
    return None


def _resolve_direction(signal: Any) -> str:
    raw = str(getattr(signal, "direction", "") or "").strip().lower()
    if raw.startswith("b"):
        return "BUY"
    if raw.startswith("s"):
        return "SELL"
    return raw.upper() or "UNKNOWN"


def _resolve_setup_type(signal: Any) -> str:
    raw = getattr(signal, "setup_type", None)
    if raw is None:
        return "GENERIC"
    val = str(raw).strip().upper()
    return val if val else "GENERIC"


def _resolve_setup_level(signal: Any) -> Optional[float]:
    lvl = _safe_float(getattr(signal, "setup_level", None))
    if lvl is not None:
        return lvl
    return _safe_float(getattr(signal, "entry_price", None))


def make_signal_key(
    signal: Any,
    *,
    symbol: Optional[str],
    entry_tf: str,
    atr_value: float,
    bucket_atr_mult: float = 0.25,
) -> Tuple[str, str, str, str, int]:
    """Build a stable dedup key: (symbol, direction, entry_tf, setup_type, setup_level_bucket)."""
    sym = str(symbol or getattr(signal, "symbol", "") or "").strip().upper()
    direction = _resolve_direction(signal)
    tf = str(entry_tf or "").strip().upper() or "UNKNOWN_TF"
    setup_type = _resolve_setup_type(signal)
    level = _resolve_setup_level(signal)
    if level is None:
        level = 0.0
    entry = _safe_float(getattr(signal, "entry_price", None))
    level_offset = float(level - entry) if entry is not None else float(level)
    atr = _safe_float(atr_value) or 0.0
    bucket_mult = abs(_safe_float(bucket_atr_mult) or 0.25)
    if bucket_mult <= 0:
        bucket_mult = 0.25
    bucket_size = atr * bucket_mult
    if bucket_size <= 0:
        bucket_size = max(abs(level_offset) * 1e-3, 1e-8)
    bucket = int(math.floor(float(level_offset) / float(bucket_size)))
    return (sym, direction, tf, setup_type, bucket)


def serialize_signal_key(key: Tuple[str, str, str, str, int]) -> str:
    return "|".join([str(x) for x in key])


def _resolve_signal_id(signal: Any) -> Optional[str]:
    raw = getattr(signal, "signal_id", None)
    if raw is None:
        return None
    val = str(raw).strip()
    return val or None


def _resolve_rearm_key(signal: Any) -> Optional[str]:
    for attr in ("rearm_key", "setup_family_key"):
        raw = getattr(signal, attr, None)
        if raw is None:
            continue
        val = str(raw).strip()
        if val:
            return val
    return None


def _make_dedup_key(
    signal: Any,
    *,
    symbol: Optional[str],
    entry_tf: str,
    atr_value: float,
    bucket_atr_mult: float = 0.25,
) -> Tuple[Any, ...]:
    rearm_key = _resolve_rearm_key(signal)
    if rearm_key:
        return ("REARM", rearm_key)
    signal_id = _resolve_signal_id(signal)
    if signal_id:
        sym = str(symbol or getattr(signal, "symbol", "") or "").strip().upper()
        direction = _resolve_direction(signal)
        tf = str(entry_tf or "").strip().upper() or "UNKNOWN_TF"
        setup_type = _resolve_setup_type(signal)
        return ("SIGID", sym, direction, tf, setup_type, signal_id)
    return make_signal_key(
        signal,
        symbol=symbol,
        entry_tf=entry_tf,
        atr_value=atr_value,
        bucket_atr_mult=bucket_atr_mult,
    )


def apply_signal_dedup(
    signals: Iterable[Any],
    *,
    symbol: str,
    entry_tf: str,
    current_bar_index: int,
    atr_value: float,
    state: Dict[Tuple[Any, ...], int],
    enabled: bool,
    cooldown_bars: int = 12,
    bucket_atr_mult: float = 0.25,
) -> Tuple[List[Any], List[Dict[str, Any]]]:
    """Apply key-based cooldown dedup and return (accepted, blocked_events)."""
    accepted: List[Any] = []
    blocked: List[Dict[str, Any]] = []
    if not enabled:
        return list(signals or []), blocked

    cd = max(1, int(cooldown_bars))
    bar_idx = int(current_bar_index)
    for sig in (signals or []):
        key = _make_dedup_key(
            sig,
            symbol=symbol,
            entry_tf=entry_tf,
            atr_value=atr_value,
            bucket_atr_mult=bucket_atr_mult,
        )
        last_seen = state.get(key)
        if last_seen is not None:
            delta = bar_idx - int(last_seen)
            if delta < cd:
                blocked.append(
                    {
                        "reason": DEDUP_REASON_COOLDOWN,
                        "key": key,
                        "key_str": serialize_signal_key(key),
                        "cooldown_remaining": int(cd - delta),
                        "signal": sig,
                    }
                )
                continue
        state[key] = bar_idx
        accepted.append(sig)
    return accepted, blocked


def _is_opposite_trend(direction: str, trend_state: str) -> bool:
    d = str(direction or "").strip().upper()
    t = str(trend_state or "").strip().upper()
    if d == "BUY" and t == "BEARISH":
        return True
    if d == "SELL" and t == "BULLISH":
        return True
    return False


def get_setup_invalidation_reason(
    *,
    direction: str,
    setup_entry: float,
    current_price: float,
    atr_value: float,
    max_move_atr_mult: float,
    trend_state: Optional[str],
    enabled: bool,
) -> Optional[str]:
    """Return invalidation reason code when setup is stale, otherwise None."""
    if not enabled:
        return None

    if _is_opposite_trend(direction, str(trend_state or "")):
        return INVALIDATION_REASON_OPPOSITE_TREND

    entry = _safe_float(setup_entry)
    price = _safe_float(current_price)
    atr = _safe_float(atr_value)
    mult = abs(_safe_float(max_move_atr_mult) or 1.5)
    if entry is None or price is None or atr is None or atr <= 0:
        return None
    if abs(price - entry) > (atr * mult):
        return INVALIDATION_REASON_MOVE_AWAY
    return None
