"""ITEE models and typed result contracts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any, Dict, List, Optional


class ITEEDataError(RuntimeError):
    """Raised when input data is structurally invalid for ITEE analysis."""


@dataclass(slots=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    synthetic: bool = False

    @classmethod
    def from_obj(cls, raw: Any) -> "Candle":
        if isinstance(raw, Candle):
            return raw
        if not isinstance(raw, dict):
            raise ITEEDataError(f"Unsupported candle payload type: {type(raw).__name__}")
        ts = raw.get("timestamp")
        if ts is None:
            ts = raw.get("time")
        if ts is None:
            raise ITEEDataError("Candle timestamp missing")
        return cls(
            timestamp=int(ts),
            open=float(raw.get("open")),
            high=float(raw.get("high")),
            low=float(raw.get("low")),
            close=float(raw.get("close")),
            volume=float(raw.get("volume")),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PivotPoint:
    index: int
    timestamp: int
    price: float
    kind: str  # HIGH | LOW
    strength: str  # MAJOR | MINOR

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class StructureEvent:
    index: int
    timestamp: int
    event_type: str  # BOS | CHOCH | INTERNAL_BREAK | FATIGUE
    direction: str  # UP | DOWN | NONE
    level_price: Optional[float] = None
    close_price: Optional[float] = None
    major: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class IndicatorSnapshot:
    ema20: Optional[float] = None
    atr14: Optional[float] = None
    sma_close50: Optional[float] = None
    sma_atr50: Optional[float] = None
    sma_vol20: Optional[float] = None
    std_vol20: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TFResult:
    label: str  # UP | DOWN | RANGE
    indicators: IndicatorSnapshot
    swings_major: List[PivotPoint] = field(default_factory=list)
    swings_minor: List[PivotPoint] = field(default_factory=list)
    structure_events: List[StructureEvent] = field(default_factory=list)
    engine_scores: Dict[str, float] = field(default_factory=dict)
    engine_diagnostics: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        return out


@dataclass(slots=True)
class MTFBiasResult:
    D1: str
    H4: str
    H1: str
    combined_bias: str
    entry_ready: bool
    entry_reason: str
    direction_side: str = "NONE"
    direction_reason: str = "NO_DIRECTION"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ITEEFlags:
    data_error: bool
    no_trade: bool
    uncertain: bool
    choppy: bool
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ITEEResult:
    per_tf: Dict[str, TFResult]
    mtf_bias: MTFBiasResult
    trend_exhaustion_score: float
    exhaustion_probability: float
    trend_phase: str
    base_engines: Dict[str, float]
    base_engine_statuses: Dict[str, str]
    reversal_zones: List[Dict[str, Any]]
    flags: ITEEFlags

    def to_dict(self) -> Dict[str, Any]:
        out = {
            "per_tf": {k: v.to_dict() for k, v in self.per_tf.items()},
            "mtf_bias": self.mtf_bias.to_dict(),
            "trend_exhaustion_score": float(self.trend_exhaustion_score),
            "exhaustion_probability": float(self.exhaustion_probability),
            "trend_phase": str(self.trend_phase),
            "base_engines": dict(self.base_engines),
            "base_engine_statuses": dict(self.base_engine_statuses),
            "reversal_zones": list(self.reversal_zones),
            "flags": self.flags.to_dict(),
        }
        return out

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)
