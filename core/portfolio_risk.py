from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

PORTFOLIO_RISK_OK = "OK"
PORTFOLIO_TOTAL_RISK_LIMIT = "PORTFOLIO_TOTAL_RISK_LIMIT"
PORTFOLIO_SYMBOL_RISK_LIMIT = "PORTFOLIO_SYMBOL_RISK_LIMIT"
PORTFOLIO_CURRENCY_RISK_LIMIT = "PORTFOLIO_CURRENCY_RISK_LIMIT"
PORTFOLIO_CORRELATION_GROUP_LIMIT = "PORTFOLIO_CORRELATION_GROUP_LIMIT"


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def _normalize_symbol(symbol: Any) -> str:
    return str(symbol or "").strip().upper()


def _normalize_direction(direction: Any) -> str:
    raw = str(direction or "").strip().upper()
    if raw.startswith("B"):
        return "BUY"
    if raw.startswith("S"):
        return "SELL"
    return ""


def _extract_attr(row: Any, keys: Iterable[str]) -> Any:
    if isinstance(row, dict):
        for key in keys:
            if key in row:
                return row.get(key)
        return None
    for key in keys:
        if hasattr(row, key):
            return getattr(row, key)
    return None


def _extract_risk_pct(row: Any, fallback: float = 0.0) -> float:
    direct = _extract_attr(row, ("risk_percent", "risk_pct"))
    if direct is not None:
        val = abs(_safe_float(direct, 0.0))
        if val > 0:
            return val

    risk_amount = _extract_attr(row, ("risk_amount_at_entry",))
    balance_ref = _extract_attr(row, ("balance_before_entry", "balance_at_entry"))
    if risk_amount is not None and balance_ref is not None:
        bal = abs(_safe_float(balance_ref, 0.0))
        if bal > 0:
            pct = abs(_safe_float(risk_amount, 0.0)) / bal * 100.0
            if pct > 0:
                return pct

    return abs(_safe_float(fallback, 0.0))


@dataclass
class _RiskItem:
    symbol: str
    direction: str
    risk_pct: float


def _to_risk_items(rows: Optional[Iterable[Any]], missing_risk_fallback: float = 0.0) -> List[_RiskItem]:
    out: List[_RiskItem] = []
    if rows is None:
        return out
    for row in rows:
        symbol = _normalize_symbol(_extract_attr(row, ("symbol",)))
        direction = _normalize_direction(
            _extract_attr(row, ("type", "side", "direction"))
        )
        if not symbol or not direction:
            continue
        risk_pct = _extract_risk_pct(row, fallback=missing_risk_fallback)
        if risk_pct <= 0:
            continue
        out.append(_RiskItem(symbol=symbol, direction=direction, risk_pct=float(risk_pct)))
    return out


def _symbol_legs(symbol: str) -> Tuple[str, str]:
    s = _normalize_symbol(symbol)
    if len(s) >= 6:
        return s[:3], s[3:6]
    return "", ""


def _currency_exposure(symbol: str, direction: str, risk_pct: float) -> Dict[str, float]:
    base, quote = _symbol_legs(symbol)
    if not base or not quote:
        return {}
    rp = abs(_safe_float(risk_pct, 0.0))
    if rp <= 0:
        return {}
    if direction == "BUY":
        return {base: rp, quote: -rp}
    if direction == "SELL":
        return {base: -rp, quote: rp}
    return {}


def _normalize_allowlist(raw: Any) -> Optional[set]:
    if not isinstance(raw, list):
        return None
    vals = {_normalize_symbol(x) for x in raw if _normalize_symbol(x)}
    return vals if vals else None


def _normalize_correlation_groups(
    raw_groups: Any, default_max_open: int
) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(raw_groups, dict):
        return out
    for name, val in raw_groups.items():
        group_name = str(name or "").strip()
        if not group_name:
            continue
        symbols: List[str] = []
        max_open = int(default_max_open)
        if isinstance(val, dict):
            symbols = [_normalize_symbol(x) for x in (val.get("symbols") or []) if _normalize_symbol(x)]
            try:
                max_open = int(val.get("max_open", default_max_open))
            except Exception:
                max_open = int(default_max_open)
        elif isinstance(val, list):
            symbols = [_normalize_symbol(x) for x in val if _normalize_symbol(x)]
        if not symbols:
            continue
        out[group_name] = {
            "symbols": set(symbols),
            "max_open": max(0, int(max_open)),
        }
    return out


def evaluate_portfolio_risk(
    *,
    candidate_symbol: str,
    candidate_direction: str,
    candidate_risk_percent: float,
    open_positions: Optional[Iterable[Any]],
    pending_orders: Optional[Iterable[Any]],
    risk_cfg: Optional[Dict[str, Any]],
) -> Tuple[bool, str, Dict[str, Any]]:
    cfg = dict(risk_cfg or {})
    enabled = bool(cfg.get("portfolio_risk_enabled", False))
    if not enabled:
        return True, PORTFOLIO_RISK_OK, {"enabled": False}

    cand_symbol = _normalize_symbol(candidate_symbol)
    cand_direction = _normalize_direction(candidate_direction)
    cand_risk_pct = abs(_safe_float(candidate_risk_percent, 0.0))
    if not cand_symbol or not cand_direction or cand_risk_pct <= 0:
        return True, PORTFOLIO_RISK_OK, {
            "enabled": True,
            "note": "candidate_missing_symbol_direction_or_risk",
        }

    missing_fallback = abs(_safe_float(cfg.get("portfolio_assume_missing_risk_pct", 0.0), 0.0))
    open_items = _to_risk_items(open_positions, missing_risk_fallback=missing_fallback)
    pending_items = _to_risk_items(pending_orders, missing_risk_fallback=max(cand_risk_pct, missing_fallback))
    all_items = open_items + pending_items

    total_open_risk = sum(abs(x.risk_pct) for x in all_items)
    max_total_risk = abs(_safe_float(cfg.get("max_total_open_risk_pct", 0.0), 0.0))
    if max_total_risk > 0 and (total_open_risk + cand_risk_pct) > (max_total_risk + 1e-12):
        return False, PORTFOLIO_TOTAL_RISK_LIMIT, {
            "projected_total_open_risk_pct": float(total_open_risk + cand_risk_pct),
            "max_total_open_risk_pct": float(max_total_risk),
        }

    symbol_open_risk = sum(abs(x.risk_pct) for x in all_items if x.symbol == cand_symbol)
    max_symbol_risk = abs(_safe_float(cfg.get("max_symbol_open_risk_pct", 0.0), 0.0))
    if max_symbol_risk > 0 and (symbol_open_risk + cand_risk_pct) > (max_symbol_risk + 1e-12):
        return False, PORTFOLIO_SYMBOL_RISK_LIMIT, {
            "symbol": cand_symbol,
            "projected_symbol_open_risk_pct": float(symbol_open_risk + cand_risk_pct),
            "max_symbol_open_risk_pct": float(max_symbol_risk),
        }

    currency_enabled = bool(cfg.get("currency_exposure_enabled", True))
    max_currency_risk = abs(_safe_float(cfg.get("max_currency_open_risk_pct", 0.0), 0.0))
    if currency_enabled and max_currency_risk > 0:
        allowlist = _normalize_allowlist(cfg.get("currency_exposure_allowlist"))
        exposure_now: Dict[str, float] = {}
        for item in all_items:
            exp = _currency_exposure(item.symbol, item.direction, item.risk_pct)
            for cur, val in exp.items():
                exposure_now[cur] = float(exposure_now.get(cur, 0.0)) + float(val)
        exp_candidate = _currency_exposure(cand_symbol, cand_direction, cand_risk_pct)
        for cur, val in exp_candidate.items():
            if allowlist is not None and cur not in allowlist:
                continue
            projected = float(exposure_now.get(cur, 0.0)) + float(val)
            if abs(projected) > (max_currency_risk + 1e-12):
                return False, PORTFOLIO_CURRENCY_RISK_LIMIT, {
                    "currency": cur,
                    "projected_currency_exposure_pct": float(projected),
                    "max_currency_open_risk_pct": float(max_currency_risk),
                }

    corr_enabled = bool(cfg.get("correlation_guard_enabled", False))
    if corr_enabled:
        global_max_open = int(_safe_float(cfg.get("correlation_max_open_per_group", 0), 0.0))
        groups = _normalize_correlation_groups(cfg.get("correlation_groups"), default_max_open=global_max_open)
        if groups:
            for group_name, g in groups.items():
                syms = g.get("symbols", set())
                max_open = int(g.get("max_open", global_max_open) or 0)
                if max_open <= 0:
                    continue
                if cand_symbol not in syms:
                    continue
                open_symbols = {x.symbol for x in all_items if x.symbol in syms}
                projected_count = len(set(open_symbols) | {cand_symbol})
                if projected_count > max_open:
                    return False, PORTFOLIO_CORRELATION_GROUP_LIMIT, {
                        "group": str(group_name),
                        "projected_open_in_group": int(projected_count),
                        "max_open_per_group": int(max_open),
                    }

    return True, PORTFOLIO_RISK_OK, {
        "enabled": True,
        "projected_total_open_risk_pct": float(total_open_risk + cand_risk_pct),
    }


def bump_portfolio_risk_reject_stats(runtime_stats: Dict[str, Any], reason_code: str, symbol: str) -> None:
    runtime_stats["portfolio_risk_blocks"] = int(runtime_stats.get("portfolio_risk_blocks", 0) or 0) + 1

    reason_hist = runtime_stats.get("portfolio_risk_reasons", {})
    reason_key = str(reason_code or PORTFOLIO_RISK_OK)
    reason_hist[reason_key] = int(reason_hist.get(reason_key, 0) or 0) + 1
    runtime_stats["portfolio_risk_reasons"] = reason_hist

    by_symbol = runtime_stats.get("portfolio_risk_blocks_by_symbol", {})
    sym = _normalize_symbol(symbol)
    if sym:
        by_symbol[sym] = int(by_symbol.get(sym, 0) or 0) + 1
        runtime_stats["portfolio_risk_blocks_by_symbol"] = by_symbol


__all__ = [
    "PORTFOLIO_RISK_OK",
    "PORTFOLIO_TOTAL_RISK_LIMIT",
    "PORTFOLIO_SYMBOL_RISK_LIMIT",
    "PORTFOLIO_CURRENCY_RISK_LIMIT",
    "PORTFOLIO_CORRELATION_GROUP_LIMIT",
    "evaluate_portfolio_risk",
    "bump_portfolio_risk_reject_stats",
]
