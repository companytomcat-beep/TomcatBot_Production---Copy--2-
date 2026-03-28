from __future__ import annotations

from core.wall_hunter.engine import analyze_4h_context
from core.wall_hunter.models import Candle


def _golden_candles(n: int = 320) -> list[Candle]:
    wave = [0, 1, 2, 3, 2, 1, 0, -1, -2, -3, -2, -1]
    out: list[Candle] = []
    for i in range(n):
        base = 1800.0 + (i * 0.05)
        w = float(wave[i % len(wave)])
        op = base + (w * 0.4)
        cl = base + ((w + 0.6) * 0.4)
        hi = max(op, cl) + 0.6 + (0.15 if i % 17 == 0 else 0.0)
        lo = min(op, cl) - 0.6 - (0.15 if i % 19 == 0 else 0.0)
        vol = 1000.0 + float((i % 30) * 12) + (700.0 if i % 20 == 0 else 0.0)
        out.append(
            Candle(
                timestamp=1_700_000_000 + i * 14400,
                open=op,
                high=hi,
                low=lo,
                close=cl,
                volume=vol,
            )
        )
    return out


def test_wall_hunter_golden_fixture_stable_fields():
    candles = _golden_candles()
    result = analyze_4h_context(
        candles,
        symbol="XAUUSD",
        pip_size=0.01,
        atr_mode="TR",
        top_k_liquidity=10,
    )
    assert result.timeframe == "H4"
    assert result.symbol == "XAUUSD"
    assert result.pip_size == 0.01
    assert result.meta.get("candles_used") == 300
    assert result.meta.get("atr_mode") == "TR"
    assert result.meta.get("last_confirmed_direction") in {"UP", "DOWN", "UNKNOWN"}
    assert len(result.pivots) > 0
    assert len(result.liquidity_pools) > 0
    assert isinstance(result.projected_path.target_type, str)
    assert "structure_events" in result.to_json()


def test_wall_hunter_respects_top_k_liquidity_limit():
    candles = _golden_candles()
    result = analyze_4h_context(
        candles,
        symbol="XAUUSD",
        pip_size=0.01,
        atr_mode="TR",
        top_k_liquidity=3,
    )
    assert len(result.liquidity_pools) == 3
