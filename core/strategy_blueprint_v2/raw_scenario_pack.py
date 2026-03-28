"""Raw-data laboratory scenario pack for direct module-engine auditing."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.itee.models import Candle as ITEECandle
from core.sl_finder_ghost.models import Candle as GhostCandle
from core.wall_hunter.models import Candle as WallCandle


TEHRAN = timezone(timedelta(minutes=210))


@dataclass(slots=True)
class RawModuleInputs:
    itee_d1: List[ITEECandle] = field(default_factory=list)
    itee_h4: List[ITEECandle] = field(default_factory=list)
    itee_h1: List[ITEECandle] = field(default_factory=list)
    avandra_h4: List[Dict[str, Any]] = field(default_factory=list)
    avandra_h1: List[Dict[str, Any]] = field(default_factory=list)
    avandra_m15: List[Dict[str, Any]] = field(default_factory=list)
    avandra_asset: str = "EURUSD"
    avandra_require_delta: bool = False
    ghost_h4: List[GhostCandle] = field(default_factory=list)
    ghost_h1: List[GhostCandle] = field(default_factory=list)
    ghost_m15: List[GhostCandle] = field(default_factory=list)
    ghost_entry: float = 101.0
    ghost_tick_size: float = 0.1
    wall_h4: List[WallCandle] = field(default_factory=list)
    wall_symbol: str = "XAUUSD"
    wall_pip_size: float = 0.01


@dataclass(slots=True)
class RawScenarioExpectation:
    itee_allowed_side: Optional[str] = None
    itee_combined_bias: Optional[str] = None
    itee_entry_reason: Optional[str] = None
    itee_blocked: Optional[bool] = None
    avandra_status: Optional[str] = None
    avandra_side: Optional[str] = None
    avandra_reason: Optional[str] = None
    avandra_h4_zone: Optional[str] = None
    avandra_data_error: Optional[bool] = None
    ghost_selected_tf: Optional[str] = None
    ghost_data_error: Optional[bool] = None
    ghost_blocking_reason_contains: Optional[str] = None
    wall_min_targets: Optional[int] = None
    wall_projected_path: Optional[str] = None
    wall_target_type: Optional[str] = None
    wall_strong_path: Optional[bool] = None


@dataclass(slots=True)
class RawModuleScenario:
    name: str
    description: str
    inputs: RawModuleInputs
    expected: RawScenarioExpectation


def _ts_tehran(y: int, m: int, d: int, hh: int, mm: int) -> int:
    local = datetime(y, m, d, hh, mm, tzinfo=TEHRAN)
    return int(local.astimezone(timezone.utc).timestamp())


def _itee_series(
    *,
    step_seconds: int,
    count: int,
    start_ts: int,
    start_price: float,
    moves: List[float],
) -> List[ITEECandle]:
    rows: List[ITEECandle] = []
    price = float(start_price)
    for i in range(int(count)):
        move = float(moves[i % len(moves)])
        open_ = float(price)
        close = float(price + move)
        spread = abs(float(move))
        high = max(open_, close) + (spread * 0.2) + 0.05
        low = min(open_, close) - (spread * 0.2) - 0.05
        rows.append(
            ITEECandle(
                timestamp=int(start_ts + (i * step_seconds)),
                open=float(open_),
                high=float(high),
                low=float(low),
                close=float(close),
                volume=float(1000 + i),
            )
        )
        price = close
    return rows


def _ghost_pattern(*, step_seconds: int, start_ts: int, base_price: float = 100.0) -> List[GhostCandle]:
    rows: List[GhostCandle] = []
    ts = int(start_ts)
    price = float(base_price)
    for _ in range(20):
        open_ = round(price, 1)
        close = round(price + 0.1, 1)
        rows.append(
            GhostCandle(
                timestamp=ts,
                open=open_,
                high=round(close + 0.3, 1),
                low=round(open_ - 0.3, 1),
                close=close,
                volume=100.0,
            )
        )
        ts += int(step_seconds)
        price = round(price + 0.1, 1)
    rows.extend(
        [
            GhostCandle(timestamp=ts + 0 * step_seconds, open=101.0, high=101.2, low=99.8, close=100.0, volume=220.0),
            GhostCandle(timestamp=ts + 1 * step_seconds, open=100.0, high=101.5, low=99.9, close=101.4, volume=180.0),
            GhostCandle(timestamp=ts + 2 * step_seconds, open=101.4, high=102.7, low=101.2, close=102.6, volume=175.0),
            GhostCandle(timestamp=ts + 3 * step_seconds, open=102.6, high=104.0, low=102.5, close=103.9, volume=170.0),
            GhostCandle(timestamp=ts + 4 * step_seconds, open=103.9, high=104.3, low=103.4, close=104.2, volume=150.0),
            GhostCandle(timestamp=ts + 5 * step_seconds, open=104.2, high=104.8, low=103.8, close=104.7, volume=140.0),
        ]
    )
    return rows


def _ghost_gap_pattern(*, step_seconds: int, start_ts: int) -> List[GhostCandle]:
    rows = _ghost_pattern(step_seconds=step_seconds, start_ts=start_ts)
    if len(rows) >= 10:
        del rows[-5]
    return rows


def _ghost_neutral_pattern(*, step_seconds: int, start_ts: int, base_price: float = 100.0) -> List[GhostCandle]:
    rows: List[GhostCandle] = []
    ts = int(start_ts)
    wave = [0.2, -0.2, 0.1, -0.1, 0.2, -0.2, 0.1, -0.1]
    price = float(base_price)
    for i in range(26):
        move = float(wave[i % len(wave)])
        open_ = round(price, 1)
        close = round(price + move, 1)
        high = round(max(open_, close) + 0.2, 1)
        low = round(min(open_, close) - 0.2, 1)
        rows.append(
            GhostCandle(
                timestamp=ts,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=90.0 + float(i % 5),
            )
        )
        ts += int(step_seconds)
        price = round(base_price + wave[(i + 1) % len(wave)], 1)
    return rows


def _wall_golden(n: int = 320) -> List[WallCandle]:
    wave = [0, 1, 2, 3, 2, 1, 0, -1, -2, -3, -2, -1]
    rows: List[WallCandle] = []
    for i in range(int(n)):
        base = 1800.0 + (i * 0.05)
        w = float(wave[i % len(wave)])
        open_ = base + (w * 0.4)
        close = base + ((w + 0.6) * 0.4)
        high = max(open_, close) + 0.6 + (0.15 if i % 17 == 0 else 0.0)
        low = min(open_, close) - 0.6 - (0.15 if i % 19 == 0 else 0.0)
        volume = 1000.0 + float((i % 30) * 12) + (700.0 if i % 20 == 0 else 0.0)
        rows.append(
            WallCandle(
                timestamp=int(1_700_000_000 + (i * 14400)),
                open=float(open_),
                high=float(high),
                low=float(low),
                close=float(close),
                volume=float(volume),
            )
        )
    return rows


def _wall_bearish_strong() -> List[WallCandle]:
    rows = list(_wall_golden())
    tail = 12
    start = len(rows) - tail
    prev = float(rows[start - 1].close)
    for idx, i in enumerate(range(start, len(rows))):
        drift = -0.2
        volume = 2500.0 if idx >= (tail - 4) else float(rows[i].volume)
        open_ = prev
        close = prev + drift
        rows[i] = WallCandle(
            timestamp=int(rows[i].timestamp),
            open=float(open_),
            high=float(max(open_, close) + 0.6),
            low=float(min(open_, close) - 0.6),
            close=float(close),
            volume=float(volume),
        )
        prev = close
    return rows


def _wall_bullish_strong() -> List[WallCandle]:
    mirrored: List[WallCandle] = []
    axis = 3600.0
    for row in _wall_bearish_strong():
        open_ = axis - float(row.open)
        high = axis - float(row.low)
        low = axis - float(row.high)
        close = axis - float(row.close)
        mirrored.append(
            WallCandle(
                timestamp=int(row.timestamp),
                open=float(open_),
                high=float(max(open_, high, low, close)),
                low=float(min(open_, high, low, close)),
                close=float(close),
                volume=float(row.volume),
            )
        )
    return mirrored


def _avandra_sell_h4() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 22, 0, 0)
    for i in range(20):
        low = 1.0700 + (0.0005 * i)
        high = low + 0.0020
        close = low + 0.0012
        if i == 19:
            close = 1.0860
            high = 1.0900
            low = 1.0700
        rows.append(
            {
                "timestamp": int(base_ts + (i * 14400)),
                "open": low + 0.0006,
                "high": high,
                "low": low,
                "close": close,
                "volume": 100 + i,
                "delta": None,
            }
        )
    return rows


def _avandra_sell_h1() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 25, 0, 0)
    for i in range(30):
        open_ = 1.0830 + (0.00003 * i)
        rows.append(
            {
                "timestamp": int(base_ts + (i * 3600)),
                "open": open_,
                "high": open_ + 0.0005,
                "low": open_ - 0.0004,
                "close": open_ + 0.0001,
                "volume": 80 + i,
                "delta": None,
            }
        )
    return rows


def _avandra_sell_m15(*, no_trigger: bool = False, missing_delta: bool = False) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 26, 3, 30)
    asia_closes = [1.08450, 1.08458, 1.08498, 1.08505, 1.08512, 1.08520, 1.085410526, 1.08560]
    for i in range(60):
        ts = int(base_ts + (i * 900))
        if i < len(asia_closes):
            close = asia_closes[i]
            open_ = close - 0.00004
            high = close + 0.00009 + (i * 0.00001)
            low = close - 0.00009 - (i * 0.00001)
            volume = 100 + i
            delta = None if missing_delta else 100.0 + i
        else:
            close = 1.08510 + ((i % 5) * 0.00003)
            open_ = close - 0.00002
            high = close + 0.00022 + ((i % 3) * 0.00001)
            low = close - 0.00022 - ((i % 4) * 0.00001)
            volume = 105 + (i % 7)
            delta = None if missing_delta else 120.0 + (i % 15)

        if i == 52:
            open_ = 1.08570
            high = 1.08650
            low = 1.08490
            close = 1.08520
            volume = 130.0
            delta = None if missing_delta else 800.0
        if i == 53:
            if no_trigger:
                open_ = 1.08520
                high = 1.08550
                low = 1.08480
                close = 1.08510
                volume = 110.0
                delta = None if missing_delta else -100.0
            else:
                open_ = 1.08520
                high = 1.08540
                low = 1.08390
                close = 1.08400
                volume = 300.0
                delta = None if missing_delta else -1200.0

        rows.append(
            {
                "timestamp": ts,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "delta": delta,
            }
        )
    return rows


def _avandra_buy_h4() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 22, 0, 0)
    for i in range(20):
        high = 1.0900 - (0.0005 * i)
        low = high - 0.0020
        close = high - 0.0012
        if i == 19:
            high = 1.0900
            low = 1.0700
            close = 1.0740
        rows.append(
            {
                "timestamp": int(base_ts + (i * 14400)),
                "open": close - 0.0006,
                "high": high,
                "low": low,
                "close": close,
                "volume": 100 + i,
                "delta": None,
            }
        )
    return rows


def _avandra_buy_h1() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 25, 0, 0)
    for i in range(30):
        open_ = 1.0770 - (0.00003 * i)
        rows.append(
            {
                "timestamp": int(base_ts + (i * 3600)),
                "open": open_,
                "high": open_ + 0.0004,
                "low": open_ - 0.0005,
                "close": open_ - 0.0001,
                "volume": 80 + i,
                "delta": None,
            }
        )
    return rows


def _avandra_buy_m15() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 26, 3, 30)
    asia_closes = [1.07560, 1.07552, 1.07512, 1.07505, 1.07498, 1.07490, 1.074689474, 1.07450]
    for i in range(60):
        ts = int(base_ts + (i * 900))
        if i < len(asia_closes):
            close = asia_closes[i]
            open_ = close + 0.00004
            high = close + 0.00009 + (i * 0.00001)
            low = close - 0.00009 - (i * 0.00001)
            volume = 100 + i
            delta = -100.0 - i
        else:
            close = 1.07490 - ((i % 5) * 0.00003)
            open_ = close + 0.00002
            high = close + 0.00022 + ((i % 4) * 0.00001)
            low = close - 0.00022 - ((i % 3) * 0.00001)
            volume = 105 + (i % 7)
            delta = -120.0 - (i % 15)
        if i == 52:
            open_ = 1.07430
            high = 1.07510
            low = 1.07350
            close = 1.07480
            volume = 130.0
            delta = -800.0
        if i == 53:
            open_ = 1.07480
            high = 1.07610
            low = 1.07460
            close = 1.07600
            volume = 300.0
            delta = 1200.0
        rows.append(
            {
                "timestamp": ts,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "delta": delta,
            }
        )
    return rows


def _avandra_eq_h4() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 22, 0, 0)
    closes = [
        1.0800,
        1.0820,
        1.0840,
        1.0860,
        1.0880,
        1.0860,
        1.0840,
        1.0820,
        1.0800,
        1.0780,
        1.0760,
        1.0740,
        1.0720,
        1.0740,
        1.0760,
        1.0780,
        1.0800,
        1.0820,
        1.0840,
        1.0801,
    ]
    for i, close in enumerate(closes):
        open_ = closes[i - 1] if i > 0 else close
        rows.append(
            {
                "timestamp": int(base_ts + (i * 14400)),
                "open": open_,
                "high": max(open_, close) + 0.0008,
                "low": min(open_, close) - 0.0008,
                "close": close,
                "volume": 100 + i,
                "delta": None,
            }
        )
    return rows


def _avandra_eq_h1() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 25, 0, 0)
    for i in range(30):
        open_ = 1.0790 + (0.00002 * i)
        rows.append(
            {
                "timestamp": int(base_ts + (i * 3600)),
                "open": open_,
                "high": open_ + 0.0005,
                "low": open_ - 0.0004,
                "close": open_ + 0.0001,
                "volume": 80 + i,
                "delta": None,
            }
        )
    return rows


def _avandra_eq_m15(*, low_volume: bool) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    base_ts = _ts_tehran(2026, 2, 26, 3, 30)
    asia_closes = [1.0797, 1.0798, 1.0799, 1.0800, 1.0801, 1.0800, 1.0799, 1.0798]
    for i in range(60):
        ts = int(base_ts + (i * 900))
        if i < len(asia_closes):
            close = asia_closes[i]
            open_ = close + 0.00001
            high = close + 0.00010
            low = close - 0.00010
            volume = 100 + i
            delta = -30.0 + i
        else:
            close = 1.0799 + ((i % 5) * 0.00002)
            open_ = close - 0.00001
            high = close + 0.00014
            low = close - 0.00014
            volume = 90 + (i % 5)
            delta = 50.0 + (i % 9)
        if i == 52:
            open_ = 1.07985
            high = 1.08005
            low = 1.0790
            close = 1.07995
            volume = 140.0
            delta = -400.0
        if i == 53:
            if low_volume:
                open_ = 1.07995
                high = 1.08045
                low = 1.07990
                close = 1.08035
                volume = 95.0
                delta = 150.0
            else:
                open_ = 1.07995
                high = 1.08095
                low = 1.07990
                close = 1.08085
                volume = 260.0
                delta = 950.0
        rows.append(
            {
                "timestamp": ts,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "delta": delta,
            }
        )
    return rows


def build_raw_module_scenarios() -> Dict[str, RawModuleScenario]:
    bull_moves = [0.6, 0.4, -0.1, 0.2, 0.2, -0.2, 0.2, 0.6, -0.2, 0.2, -0.2, 0.4]
    bear_moves = [-0.6, 0.1, -0.2, -0.4, -0.6, 0.2, -0.6, 0.2, 0.1, 0.1, 0.2, -0.4]
    pullback_moves = [0.2, -0.6, 0.2, -0.6, -0.6, -0.6, -0.4, -0.4, 0.2, -0.6, 0.1, -0.2]
    d1_up_moves = [1.0, 0.6, 0.8, -0.1]
    d1_down_moves = [-1.0, -0.6, -0.8, 0.1]
    d1_range_moves = [0.3, -0.3, 0.21, -0.21]

    itee_bull_d1 = _itee_series(step_seconds=86400, count=520, start_ts=1_700_000_000, start_price=100.0, moves=d1_up_moves)
    itee_bear_d1 = _itee_series(step_seconds=86400, count=520, start_ts=1_700_000_000, start_price=200.0, moves=d1_down_moves)
    itee_range_d1 = _itee_series(step_seconds=86400, count=520, start_ts=1_700_000_000, start_price=100.0, moves=d1_range_moves)
    itee_bull_h4 = _itee_series(step_seconds=14400, count=520, start_ts=1_700_000_000, start_price=100.0, moves=bull_moves)
    itee_bull_h1 = _itee_series(step_seconds=3600, count=520, start_ts=1_700_000_000, start_price=100.0, moves=bull_moves)
    itee_bear_h4 = _itee_series(step_seconds=14400, count=520, start_ts=1_700_000_000, start_price=200.0, moves=bear_moves)
    itee_bear_h1 = _itee_series(step_seconds=3600, count=520, start_ts=1_700_000_000, start_price=200.0, moves=bear_moves)
    itee_pullback_h4 = _itee_series(step_seconds=14400, count=520, start_ts=1_700_000_000, start_price=200.0, moves=pullback_moves)

    ghost_h4 = _ghost_pattern(step_seconds=14400, start_ts=1_700_000_000)
    ghost_h1 = _ghost_pattern(step_seconds=3600, start_ts=1_700_000_000)
    ghost_m15 = _ghost_pattern(step_seconds=900, start_ts=1_700_000_000)
    ghost_h4_neutral = _ghost_neutral_pattern(step_seconds=14400, start_ts=1_700_000_000, base_price=150.0)
    ghost_h1_neutral = _ghost_neutral_pattern(step_seconds=3600, start_ts=1_700_000_000, base_price=120.0)
    ghost_m15_neutral = _ghost_neutral_pattern(step_seconds=900, start_ts=1_700_000_000, base_price=100.0)
    ghost_gap_h4 = _ghost_gap_pattern(step_seconds=14400, start_ts=1_700_000_000)
    ghost_gap_h1 = _ghost_gap_pattern(step_seconds=3600, start_ts=1_700_000_000)
    ghost_gap_m15 = _ghost_gap_pattern(step_seconds=900, start_ts=1_700_000_000)

    wall_bull = _wall_bullish_strong()
    wall_bull_fallback = _wall_golden()
    wall_bear = _wall_bearish_strong()

    scenarios: Dict[str, RawModuleScenario] = {
        "healthy_bullish_trend_buy": RawModuleScenario(
            name="healthy_bullish_trend_buy",
            description="روند صعودی سالم با داده خام",
            inputs=RawModuleInputs(
                itee_d1=itee_bull_d1,
                itee_h4=itee_bull_h4,
                itee_h1=itee_bull_h1,
                avandra_h4=_avandra_buy_h4(),
                avandra_h1=_avandra_buy_h1(),
                avandra_m15=_avandra_buy_m15(),
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1,
                ghost_m15=ghost_m15,
                wall_h4=wall_bull,
            ),
            expected=RawScenarioExpectation(
                itee_allowed_side="BUY",
                itee_combined_bias="Bullish_Trend",
                itee_entry_reason="TREND_ALIGNED",
                itee_blocked=False,
                avandra_status="SET-READY",
                avandra_side="BUY",
                avandra_reason="OK",
                avandra_h4_zone="DISCOUNT",
                avandra_data_error=False,
                ghost_selected_tf="M15",
                ghost_data_error=False,
                wall_min_targets=3,
                wall_projected_path="BULLISH_CONTINUATION_TO_BUY_SIDE_LIQUIDITY",
                wall_target_type="BSL",
                wall_strong_path=True,
            ),
        ),
        "healthy_bearish_trend_sell": RawModuleScenario(
            name="healthy_bearish_trend_sell",
            description="روند نزولی سالم با داده خام",
            inputs=RawModuleInputs(
                itee_d1=itee_bear_d1,
                itee_h4=itee_bear_h4,
                itee_h1=itee_bear_h1,
                avandra_h4=_avandra_sell_h4(),
                avandra_h1=_avandra_sell_h1(),
                avandra_m15=_avandra_sell_m15(),
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1,
                ghost_m15=ghost_m15,
                wall_h4=wall_bear,
            ),
            expected=RawScenarioExpectation(
                itee_allowed_side="SELL",
                itee_combined_bias="Bearish_Trend",
                itee_entry_reason="TREND_ALIGNED",
                itee_blocked=False,
                avandra_status="SET-READY",
                avandra_side="SELL",
                avandra_reason="OK",
                avandra_h4_zone="PREMIUM",
                avandra_data_error=False,
                ghost_selected_tf="M15",
                ghost_data_error=False,
                wall_min_targets=3,
                wall_projected_path="BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY",
                wall_target_type="SSL",
                wall_strong_path=True,
            ),
        ),
        "valid_pullback_entry": RawModuleScenario(
            name="valid_pullback_entry",
            description="پولبک معتبر خام",
            inputs=RawModuleInputs(
                itee_d1=itee_bull_d1,
                itee_h4=itee_pullback_h4,
                itee_h1=itee_bull_h1,
                avandra_h4=_avandra_buy_h4(),
                avandra_h1=_avandra_buy_h1(),
                avandra_m15=_avandra_buy_m15(),
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1,
                ghost_m15=ghost_m15,
                wall_h4=wall_bull,
            ),
            expected=RawScenarioExpectation(
                itee_allowed_side="BUY",
                itee_combined_bias="Bullish_Pullback",
                itee_entry_reason="H1_FLIP_CONFIRMED",
                itee_blocked=False,
                avandra_status="SET-READY",
                avandra_side="BUY",
                ghost_selected_tf="M15",
            ),
        ),
        "range_probe_entry": RawModuleScenario(
            name="range_probe_entry",
            description="پروب محدوده خام",
            inputs=RawModuleInputs(
                itee_d1=itee_range_d1,
                itee_h4=itee_bull_h4,
                itee_h1=itee_bull_h1,
                avandra_h4=_avandra_buy_h4(),
                avandra_h1=_avandra_buy_h1(),
                avandra_m15=_avandra_buy_m15(),
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1,
                ghost_m15=ghost_m15,
                wall_h4=wall_bull,
            ),
            expected=RawScenarioExpectation(
                itee_allowed_side="BUY",
                itee_combined_bias="Range_Bullish_Probe",
                itee_entry_reason="D1_RANGE_H4_H1_BULLISH",
                itee_blocked=False,
                avandra_status="SET-READY",
                avandra_side="BUY",
                ghost_selected_tf="M15",
            ),
        ),
        "itee_avandra_direction_conflict": RawModuleScenario(
            name="itee_avandra_direction_conflict",
            description="تعارض جهت بین ایتی و آواندرا روی داده خام",
            inputs=RawModuleInputs(
                itee_d1=itee_bear_d1,
                itee_h4=itee_bear_h4,
                itee_h1=itee_bear_h1,
                avandra_h4=_avandra_buy_h4(),
                avandra_h1=_avandra_buy_h1(),
                avandra_m15=_avandra_buy_m15(),
            ),
            expected=RawScenarioExpectation(
                itee_allowed_side="SELL",
                itee_combined_bias="Bearish_Trend",
                avandra_status="SET-READY",
                avandra_side="BUY",
            ),
        ),
        "ghost_primary_m15": RawModuleScenario(
            name="ghost_primary_m15",
            description="انتخاب حد ضرر از ام۱۵ با داده خام",
            inputs=RawModuleInputs(
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1,
                ghost_m15=ghost_m15,
            ),
            expected=RawScenarioExpectation(
                ghost_selected_tf="M15",
                ghost_data_error=False,
            ),
        ),
        "ghost_fallback_h1": RawModuleScenario(
            name="ghost_fallback_h1",
            description="افت حد ضرر به اچ۱ با داده خام",
            inputs=RawModuleInputs(
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1,
                ghost_m15=ghost_m15_neutral,
            ),
            expected=RawScenarioExpectation(
                ghost_selected_tf="H1",
                ghost_data_error=False,
            ),
        ),
        "ghost_fallback_h4": RawModuleScenario(
            name="ghost_fallback_h4",
            description="افت حد ضرر به اچ۴ با داده خام",
            inputs=RawModuleInputs(
                ghost_h4=ghost_h4,
                ghost_h1=ghost_h1_neutral,
                ghost_m15=ghost_m15_neutral,
            ),
            expected=RawScenarioExpectation(
                ghost_selected_tf="H4",
                ghost_data_error=False,
            ),
        ),
        "ghost_data_error_blocks_trade": RawModuleScenario(
            name="ghost_data_error_blocks_trade",
            description="خطای داده در گاست روی داده خام",
            inputs=RawModuleInputs(
                ghost_h4=ghost_gap_h4,
                ghost_h1=ghost_gap_h1,
                ghost_m15=ghost_gap_m15,
            ),
            expected=RawScenarioExpectation(
                ghost_data_error=True,
                ghost_blocking_reason_contains="ERR_INCOMPLETE_DATA",
            ),
        ),
        "wall_multi_target_projection": RawModuleScenario(
            name="wall_multi_target_projection",
            description="چند هدف معتبر در وال هانتر روی داده خام",
            inputs=RawModuleInputs(
                wall_h4=wall_bear,
            ),
            expected=RawScenarioExpectation(
                wall_min_targets=3,
                wall_projected_path="BEARISH_CONTINUATION_TO_SELL_SIDE_LIQUIDITY",
                wall_target_type="SSL",
                wall_strong_path=True,
            ),
        ),
        "avandra_sweep_without_displacement": RawModuleScenario(
            name="avandra_sweep_without_displacement",
            description="سویپ بدون جابه‌جایی روی داده خام",
            inputs=RawModuleInputs(
                avandra_h4=_avandra_sell_h4(),
                avandra_h1=_avandra_sell_h1(),
                avandra_m15=_avandra_sell_m15(no_trigger=True),
            ),
            expected=RawScenarioExpectation(
                avandra_status="OBSERVATION",
                avandra_side="SELL",
                avandra_reason="NO_TRIGGER",
                avandra_h4_zone="PREMIUM",
                avandra_data_error=False,
            ),
        ),
        "equilibrium_low_volume": RawModuleScenario(
            name="equilibrium_low_volume",
            description="تعادل با حجم ناکافی روی داده خام",
            inputs=RawModuleInputs(
                avandra_h4=_avandra_eq_h4(),
                avandra_h1=_avandra_eq_h1(),
                avandra_m15=_avandra_eq_m15(low_volume=True),
            ),
            expected=RawScenarioExpectation(
                avandra_status="OBSERVATION",
                avandra_side="BUY",
                avandra_reason="EQUILIBRIUM_REQUIRES_2X_VOLUME",
                avandra_h4_zone="EQUILIBRIUM",
                avandra_data_error=False,
            ),
        ),
        "equilibrium_healthy_volume": RawModuleScenario(
            name="equilibrium_healthy_volume",
            description="تعادل با حجم کافی روی داده خام",
            inputs=RawModuleInputs(
                avandra_h4=_avandra_eq_h4(),
                avandra_h1=_avandra_eq_h1(),
                avandra_m15=_avandra_eq_m15(low_volume=False),
            ),
            expected=RawScenarioExpectation(
                avandra_status="SET-READY",
                avandra_side="BUY",
                avandra_reason="OK",
                avandra_h4_zone="EQUILIBRIUM",
                avandra_data_error=False,
            ),
        ),
        "missing_delta_blocks_trade": RawModuleScenario(
            name="missing_delta_blocks_trade",
            description="دلتا گم‌شده روی داده خام",
            inputs=RawModuleInputs(
                avandra_h4=_avandra_sell_h4(),
                avandra_h1=_avandra_sell_h1(),
                avandra_m15=_avandra_sell_m15(missing_delta=True),
                avandra_require_delta=True,
            ),
            expected=RawScenarioExpectation(
                avandra_status="NO-TRADE",
                avandra_side="NONE",
                avandra_reason="DELTA_REQUIRED_BUT_MISSING",
                avandra_data_error=True,
            ),
        ),
        "weekend_gap_data_guard": RawModuleScenario(
            name="weekend_gap_data_guard",
            description="گارد شکاف داده در گاست روی داده خام",
            inputs=RawModuleInputs(
                ghost_h4=ghost_gap_h4,
                ghost_h1=ghost_gap_h1,
                ghost_m15=ghost_gap_m15,
            ),
            expected=RawScenarioExpectation(
                ghost_data_error=True,
                ghost_blocking_reason_contains="ERR_INCOMPLETE_DATA",
            ),
        ),
        "wall_bullish_fallback_pool": RawModuleScenario(
            name="wall_bullish_fallback_pool",
            description="Weak bullish wall scenario should fall back to the highest-score pool.",
            inputs=RawModuleInputs(
                wall_h4=wall_bull_fallback,
            ),
            expected=RawScenarioExpectation(
                wall_min_targets=3,
                wall_projected_path="FALLBACK_TO_HIGHEST_SCORE_POOL",
                wall_target_type="BSL",
                wall_strong_path=False,
            ),
        ),
        "ghost_all_tf_neutral_blocks": RawModuleScenario(
            name="ghost_all_tf_neutral_blocks",
            description="All Ghost timeframes are neutral and should emit no usable stop.",
            inputs=RawModuleInputs(
                ghost_h4=ghost_h4_neutral,
                ghost_h1=ghost_h1_neutral,
                ghost_m15=ghost_m15_neutral,
            ),
            expected=RawScenarioExpectation(
                ghost_selected_tf="NONE",
                ghost_data_error=False,
                ghost_blocking_reason_contains="NO_PASSING_GHOST_STOP",
            ),
        ),
        "avandra_optional_delta_survives": RawModuleScenario(
            name="avandra_optional_delta_survives",
            description="Missing delta should not block Avandra when delta is optional.",
            inputs=RawModuleInputs(
                avandra_h4=_avandra_sell_h4(),
                avandra_h1=_avandra_sell_h1(),
                avandra_m15=_avandra_sell_m15(missing_delta=True),
                avandra_require_delta=False,
            ),
            expected=RawScenarioExpectation(
                avandra_status="SET-READY",
                avandra_side="SELL",
                avandra_reason="OK",
                avandra_h4_zone="PREMIUM",
                avandra_data_error=False,
            ),
        ),
    }
    return scenarios


__all__ = [
    "RawModuleInputs",
    "RawModuleScenario",
    "RawScenarioExpectation",
    "build_raw_module_scenarios",
]
