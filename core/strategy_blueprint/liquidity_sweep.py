"""Liquidity sweep detection for MTF entry-context guards."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import pandas as pd


def _calculate_displacement_velocity(
    df: pd.DataFrame,
    sweep_idx: int,
    return_idx: Optional[int] = None,
    lookback: int = 10,
) -> Dict[str, Any]:
    out = {"avg_body": 0.0, "return_body": 0.0, "ratio": 0.0, "displacement": False}
    if df is None or len(df) == 0 or sweep_idx < 0 or sweep_idx >= len(df):
        return out
    try:
        start = max(0, sweep_idx - lookback)
        priors = df.iloc[start:sweep_idx]
        if priors is None or len(priors) == 0:
            return out
        bodies = (priors["close"].astype(float) - priors["open"].astype(float)).abs()
        avg_body = float(bodies.mean()) if len(bodies) > 0 else 0.0
        ridx = return_idx if (return_idx is not None and 0 <= return_idx < len(df)) else (
            sweep_idx + 1 if sweep_idx + 1 < len(df) else None
        )
        if ridx is None:
            out["avg_body"] = avg_body
            return out
        ret_body = abs(float(df["close"].iat[ridx]) - float(df["open"].iat[ridx]))
        ratio = (ret_body / avg_body) if avg_body and avg_body > 0 else float("inf") if ret_body > 0 else 0.0
        out.update(
            {
                "avg_body": avg_body,
                "return_body": ret_body,
                "ratio": ratio,
                "displacement": ratio >= 1.5,
            }
        )
        return out
    except Exception:
        logging.exception("calculate_displacement_velocity failed")
        return out


def volume_confirmation(df: pd.DataFrame, idx: int, window: int = 20, multiplier: float = 1.2) -> bool:
    """Return True if volume at idx (or the next candle) >= multiplier * MA(volume, window).

    Uses the larger of the sweep or return candle volumes when available.
    """
    if df is None or len(df) == 0:
        return False
    vol = df.get('volume')
    if vol is None:
        return False
    vol = vol.astype(float)
    ma = vol.rolling(window, min_periods=1).mean()
    try:
        base = float(ma.iat[idx])
    except Exception:
        base = float(ma.iloc[-1]) if len(ma) > 0 else 0.0
    try:
        v0 = float(vol.iat[idx])
    except Exception:
        v0 = 0.0
    v1 = 0.0
    if idx + 1 < len(vol):
        try:
            v1 = float(vol.iat[idx + 1])
        except Exception:
            v1 = 0.0
    peak = max(v0, v1)
    logging.debug('Volume confirmation: idx=%s v0=%s v1=%s ma=%s peak=%s thr=%s', idx, v0, v1, base, peak, multiplier * base)
    if base <= 0:
        return False
    return peak >= (multiplier * base)


def analyze_volume_price_divergence(df: pd.DataFrame, sweep_idx: int, return_idx: Optional[int] = None, window: int = 20) -> Dict[str, Any]:
    """Analyze divergence between price expansion and volume expansion around a sweep.

    Returns:
      {'divergence': bool, 'price_ratio': float, 'volume_ratio': float, 'divergence_score': float}
    """
    out = {'divergence': False, 'price_ratio': 0.0, 'volume_ratio': 0.0, 'divergence_score': 0.0}
    if df is None or len(df) == 0 or sweep_idx < 0 or sweep_idx >= len(df):
        return out
    try:
        if 'volume' not in df.columns:
            return out

        vol = df['volume'].astype(float)
        hi = df['high'].astype(float)
        lo = df['low'].astype(float)
        rng = (hi - lo).abs()
        avg_rng = float(rng.rolling(window, min_periods=1).mean().iat[sweep_idx])
        avg_vol = float(vol.rolling(window, min_periods=1).mean().iat[sweep_idx])
        if avg_rng <= 0 or avg_vol <= 0:
            return out

        ridx = sweep_idx if return_idx is None else int(return_idx)
        ridx = max(0, min(ridx, len(df) - 1))

        event_rng = max(float(rng.iat[sweep_idx]), float(rng.iat[ridx]))
        event_vol = max(float(vol.iat[sweep_idx]), float(vol.iat[ridx]))
        price_ratio = event_rng / avg_rng
        volume_ratio = event_vol / avg_vol
        divergence_score = abs(price_ratio - volume_ratio)
        out.update({
            'price_ratio': price_ratio,
            'volume_ratio': volume_ratio,
            'divergence_score': divergence_score,
            'divergence': divergence_score >= 0.75
        })
        return out
    except Exception:
        logging.exception('analyze_volume_price_divergence failed')
        return out


def check_liquidity_sweep(
    df: pd.DataFrame,
    level_price: float,
    direction: str,
    sweep_idx: int,
    tolerance: float = 0.0,
) -> Dict[str, Any]:
    """Detect a 'snatch' liquidity sweep.

    direction: 'bullish' when level is an EQH/swing high (price breaks above then returns),
               'bearish' when level is an EQ L / swing low (price breaks below then returns).

    Requirements:
      - The candle at `sweep_idx` must have price wick that exceeds `level_price` in the expected direction.
      - The same candle or the next candle must close back inside the level (body close <= level for bullish return, >= level for bearish return).
      - Volume confirmation: sweep or return candle volume >= 1.2 * MA20(volume).

    Returns {'swept': bool, 'volume_confirmed': bool, 'return_idx': Optional[int]}
    """
    res = {
        'swept': False,
        'volume_confirmed': False,
        'return_idx': None,
        'divergence': False,
        'price_ratio': 0.0,
        'volume_ratio': 0.0,
        'divergence_score': 0.0,
    }
    if df is None or sweep_idx < 0 or sweep_idx >= len(df):
        return res

    try:
        h = float(df['high'].iat[sweep_idx])
        l = float(df['low'].iat[sweep_idx])
        c = float(df['close'].iat[sweep_idx])
    except Exception:
        return res

    tol = abs(float(tolerance or 0.0))

    if direction == 'bullish':
        # must exceed level by wick
        if h <= (level_price - tol):
            return res
        # check if same candle closed back inside
        if c <= (level_price + tol):
            ret_idx = sweep_idx
        else:
            # check next candle close
            if sweep_idx + 1 < len(df) and float(df['close'].iat[sweep_idx + 1]) <= (level_price + tol):
                ret_idx = sweep_idx + 1
            else:
                return res
    else:
        # bearish: wick breaks below level
        if l >= (level_price + tol):
            return res
        if c >= (level_price - tol):
            ret_idx = sweep_idx
        else:
            if sweep_idx + 1 < len(df) and float(df['close'].iat[sweep_idx + 1]) >= (level_price - tol):
                ret_idx = sweep_idx + 1
            else:
                return res

    res['swept'] = True
    res['return_idx'] = int(ret_idx)
    # volume confirmation
    try:
        vol_ok = volume_confirmation(df, sweep_idx)
    except Exception:
        vol_ok = False
    # also consider return candle if different
    if not vol_ok and res['return_idx'] is not None and res['return_idx'] != sweep_idx:
        try:
            vol_ok = volume_confirmation(df, res['return_idx'])
        except Exception:
            vol_ok = False

    res['volume_confirmed'] = bool(vol_ok)
    div = analyze_volume_price_divergence(df, sweep_idx, return_idx=res.get('return_idx'))
    res.update(div)
    return res


def calculate_displacement_velocity(
    df: pd.DataFrame,
    sweep_idx: int,
    return_idx: Optional[int] = None,
    lookback: int = 10,
) -> Dict[str, Any]:
    return _calculate_displacement_velocity(df, sweep_idx, return_idx=return_idx, lookback=lookback)


def collect_sweep_candidates(
    df: pd.DataFrame,
    *,
    direction: str,
    level_groups: Optional[List[Dict[str, Any]]] = None,
    swings: Optional[List[Dict[str, Any]]] = None,
    tolerance: float = 0.0,
    lookback_bars: int = 120,
    max_candidates: int = 16,
    decision_min_idx: Optional[int] = None,
    sweep_func=None,
) -> Dict[str, Any]:
    """Collect causal sweep candidates against EQ pools + swing points.

    Returns:
      {
        "candidates": [
          {
            "time": <timestamp or None>,
            "sweep_idx": int,
            "return_idx": int,
            "decision_idx": int,
            "direction": "bullish" | "bearish",
            "swept_level_price": float,
            "distance_to_level": float,
            "volume_confirmed": bool,
            "divergence": bool,
            "divergence_score": float,
            "price_ratio": float,
            "volume_ratio": float,
            "formed_idx": Optional[int],
            "source": str,
          }
        ],
        "counters": {...},
        "rejected_reasons": {...},
      }
    """
    out: Dict[str, Any] = {
        "candidates": [],
        "counters": {
            "anchors_total": 0,
            "anchors_from_eq": 0,
            "anchors_from_swings": 0,
            "sweep_candidates_found": 0,
        },
        "rejected_reasons": {},
    }
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        out["rejected_reasons"]["EMPTY_DF"] = 1
        return out

    dkey = str(direction or "").strip().lower()
    if dkey not in ("bullish", "bearish"):
        out["rejected_reasons"]["INVALID_DIRECTION"] = 1
        return out

    def _rej(code: str) -> None:
        out["rejected_reasons"][code] = int(out["rejected_reasons"].get(code, 0)) + 1

    n = len(df)
    window_start = max(0, n - max(1, int(lookback_bars)))
    tol = abs(float(tolerance or 0.0))
    checker = sweep_func if callable(sweep_func) else check_liquidity_sweep

    anchors: List[Dict[str, Any]] = []
    for g in (level_groups or []):
        try:
            price = float(g.get("price"))
        except Exception:
            _rej("NO_LEVEL_PRICE")
            continue
        formed_idx = None
        try:
            idxs = g.get("indices") or []
            idxs = [int(i) for i in idxs if i is not None]
            if idxs:
                formed_idx = max(idxs)
        except Exception:
            formed_idx = None
        anchors.append(
            {
                "source": "EQ_LEVEL",
                "price": price,
                "formed_idx": formed_idx,
            }
        )
        out["counters"]["anchors_from_eq"] = int(out["counters"]["anchors_from_eq"]) + 1

    stype = "low" if dkey == "bearish" else "high"
    for s in (swings or []):
        try:
            if str(s.get("type", "")).lower() != stype:
                continue
            price = float(s.get("price"))
            raw_idx = s.get("idx")
            formed_idx = int(raw_idx) if raw_idx is not None else None
        except Exception:
            continue
        anchors.append(
            {
                "source": f"SWING_{stype.upper()}",
                "price": price,
                "formed_idx": formed_idx,
            }
        )
        out["counters"]["anchors_from_swings"] = int(out["counters"]["anchors_from_swings"]) + 1

    if not anchors:
        _rej("NO_ANCHORS")
        return out

    bucket = max(tol, 1e-8)
    dedup: Dict[int, Dict[str, Any]] = {}
    for a in anchors:
        key = int(round(float(a["price"]) / bucket))
        prev = dedup.get(key)
        if prev is None:
            dedup[key] = a
            continue
        prev_idx = prev.get("formed_idx")
        cur_idx = a.get("formed_idx")
        if cur_idx is not None and (prev_idx is None or int(cur_idx) > int(prev_idx)):
            dedup[key] = a
    anchors = list(dedup.values())
    out["counters"]["anchors_total"] = len(anchors)

    min_decision_idx: Optional[int]
    try:
        min_decision_idx = int(decision_min_idx) if decision_min_idx is not None else None
    except Exception:
        min_decision_idx = None

    for a in anchors:
        if len(out["candidates"]) >= int(max_candidates):
            _rej("MAX_CANDIDATES_REACHED")
            break

        price = float(a["price"])
        formed_idx = a.get("formed_idx")
        start = window_start
        if formed_idx is not None:
            start = max(start, int(formed_idx))
        if start >= n:
            _rej("ANCHOR_OUTSIDE_WINDOW")
            continue

        found = False
        any_sweep_found = False
        stale_rejected = False
        selected_candidate: Optional[Dict[str, Any]] = None
        for i in range(start, n):
            try:
                sw = checker(df, price, dkey, i, tolerance=tol)
            except TypeError:
                sw = checker(df, price, dkey, i)
            if not bool(sw.get("swept", False)):
                continue
            any_sweep_found = True
            ret_idx = sw.get("return_idx")
            try:
                ret_idx_i = int(ret_idx if ret_idx is not None else i)
            except Exception:
                ret_idx_i = i
            if formed_idx is not None and ret_idx_i < int(formed_idx):
                _rej("SWEEP_BEFORE_FORMATION")
                continue
            try:
                if dkey == "bullish":
                    touched = float(df["high"].iat[int(i)])
                else:
                    touched = float(df["low"].iat[int(i)])
            except Exception:
                touched = price
            dist = abs(float(touched) - price)
            t_val = None
            try:
                if "time" in df.columns and 0 <= ret_idx_i < len(df):
                    t_val = df["time"].iat[ret_idx_i]
            except Exception:
                t_val = None
            cand = {
                "time": t_val,
                "sweep_idx": int(i),
                "return_idx": int(ret_idx_i),
                "decision_idx": int(ret_idx_i),
                "direction": dkey,
                "swept_level_price": float(price),
                "distance_to_level": float(dist),
                "volume_confirmed": bool(sw.get("volume_confirmed", False)),
                "divergence": bool(sw.get("divergence", False)),
                "divergence_score": float(sw.get("divergence_score", 0.0) or 0.0),
                "price_ratio": float(sw.get("price_ratio", 0.0) or 0.0),
                "volume_ratio": float(sw.get("volume_ratio", 0.0) or 0.0),
                "formed_idx": int(formed_idx) if formed_idx is not None else None,
                "source": str(a.get("source") or "UNKNOWN"),
            }

            # Backward-compatible mode: keep earliest valid sweep per anchor.
            if min_decision_idx is None:
                selected_candidate = cand
                found = True
                break

            # Freshness-aware mode: only keep decision bars inside recent window and
            # choose the newest candidate per anchor (closest to current bar).
            if int(cand["decision_idx"]) < int(min_decision_idx):
                if not stale_rejected:
                    _rej("STALE_SWEEP_CANDIDATE")
                    stale_rejected = True
                continue

            if selected_candidate is None:
                selected_candidate = cand
                found = True
                continue

            cur_rank = (
                int(bool(cand.get("volume_confirmed", False))),
                int(bool(cand.get("divergence", False))),
                int(cand["decision_idx"]),
                -float(cand.get("distance_to_level", 0.0) or 0.0),
            )
            best_rank = (
                int(bool(selected_candidate.get("volume_confirmed", False))),
                int(bool(selected_candidate.get("divergence", False))),
                int(selected_candidate["decision_idx"]),
                -float(selected_candidate.get("distance_to_level", 0.0) or 0.0),
            )
            if cur_rank > best_rank:
                selected_candidate = cand
            found = True

        if selected_candidate is not None:
            out["candidates"].append(selected_candidate)
            if len(out["candidates"]) >= int(max_candidates):
                continue

        if not found:
            if any_sweep_found and min_decision_idx is not None:
                if not stale_rejected:
                    _rej("STALE_SWEEP_CANDIDATE")
            else:
                _rej("NO_SWEEP_AFTER_FORMATION")

    out["counters"]["sweep_candidates_found"] = len(out["candidates"])
    return out
