"""Typed models for Wall Hunter deterministic analyzer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any, Dict, List, Optional


class WallHunterDataError(RuntimeError):
    """Raised when the input payload for Wall Hunter is invalid."""


@dataclass(slots=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float

    @classmethod
    def from_obj(cls, raw: Any) -> "Candle":
        if isinstance(raw, Candle):
            return raw
        if isinstance(raw, dict):
            ts = raw.get("timestamp", raw.get("time"))
            if ts is None:
                raise WallHunterDataError("Candle timestamp is missing")
            return cls(
                timestamp=int(ts),
                open=float(raw.get("open")),
                high=float(raw.get("high")),
                low=float(raw.get("low")),
                close=float(raw.get("close")),
                volume=float(raw.get("volume", raw.get("tick_volume", 0.0))),
            )
        if isinstance(raw, (list, tuple)):
            if len(raw) < 6:
                raise WallHunterDataError("Array candle requires at least 6 fields")
            return cls(
                timestamp=int(raw[0]),
                open=float(raw[1]),
                high=float(raw[2]),
                low=float(raw[3]),
                close=float(raw[4]),
                volume=float(raw[5]),
            )
        raise WallHunterDataError(f"Unsupported candle payload type: {type(raw).__name__}")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Pivot:
    index: int
    timestamp: int
    type: str  # HIGH | LOW
    price: float
    candle_range: float
    atr14: Optional[float]
    passed_filter: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class LiquidityLevel:
    price: float
    type: str  # BSL | SSL
    score: float
    touches: int
    age_in_candles: int
    pivot_index: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class StructureEvent:
    index: int
    timestamp: int
    type: str  # BOS | CHoCH
    direction: str  # BULL | BEAR
    broken_pivot_index: int
    broken_pivot_price: float
    close: float
    buffer: float
    valid: bool
    reason: str
    institutional_confirmed: bool
    volume: float
    sma_vol20: Optional[float]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class OrderBlock:
    origin_index: int
    created_at_index: int
    type: str  # BULLISH | BEARISH
    range_low: float
    range_high: float
    body_ratio: float
    merged: bool
    status: str  # ACTIVE | INVALIDATED
    invalidation_index: Optional[int] = None
    mitigations: List[int] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class FVGUpdate:
    index: int
    status: str
    range_low: float
    range_high: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class FVGZone:
    created_index: int
    type: str  # BULLISH | BEARISH
    anchor_price: float
    range_low: float
    range_high: float
    status: str  # UNMITIGATED | PARTIAL | INVALIDATED | MITIGATED
    updates: List[FVGUpdate] = field(default_factory=list)
    merged_from: List[int] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["updates"] = [u.to_dict() for u in self.updates]
        return out


@dataclass(slots=True)
class SweepEvent:
    index: int
    direction: str  # BUY_SIDE | SELL_SIDE
    pivot_index: int
    pivot_price: float
    wick_extreme: float
    close: float
    atr14: float
    buffer: float
    valid: bool
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ProjectedPath:
    target_type: str
    target_level: Optional[float]
    projected_path: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ReactionLogic:
    reversal_trigger: str
    continuation_trigger: str
    conditions: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class WallHunterResult:
    symbol: Optional[str]
    timeframe: str
    pip_size: float
    indicators: Dict[str, List[Optional[float]]]
    pivots: List[Pivot]
    liquidity_pools: List[LiquidityLevel]
    structure_events: List[StructureEvent]
    order_blocks: List[OrderBlock]
    fvg_zones: List[FVGZone]
    sweeps: List[SweepEvent]
    projected_path: ProjectedPath
    reaction_logic: ReactionLogic
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "pip_size": self.pip_size,
            "indicators": self.indicators,
            "pivots": [p.to_dict() for p in self.pivots],
            "liquidity_pools": [l.to_dict() for l in self.liquidity_pools],
            "structure_events": [e.to_dict() for e in self.structure_events],
            "order_blocks": [b.to_dict() for b in self.order_blocks],
            "fvg_zones": [z.to_dict() for z in self.fvg_zones],
            "sweeps": [s.to_dict() for s in self.sweeps],
            "projected_path": self.projected_path.to_dict(),
            "reaction_logic": self.reaction_logic.to_dict(),
            "meta": dict(self.meta or {}),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)

