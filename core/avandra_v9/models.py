"""Typed models and result contracts for AVANDRA v9.1."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any, Dict, List, Optional


class AvandraDataError(RuntimeError):
    """Raised when AVANDRA input payload is structurally invalid."""


@dataclass(slots=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    delta: Optional[float] = None

    @classmethod
    def from_obj(cls, raw: Any) -> "Candle":
        if isinstance(raw, Candle):
            return raw
        if isinstance(raw, dict):
            ts = raw.get("timestamp", raw.get("time"))
            if ts is None:
                raise AvandraDataError("Candle timestamp missing")
            delta = raw.get("delta")
            return cls(
                timestamp=int(ts),
                open=float(raw.get("open")),
                high=float(raw.get("high")),
                low=float(raw.get("low")),
                close=float(raw.get("close")),
                volume=float(raw.get("volume", raw.get("tick_volume", 0.0))),
                delta=None if delta is None else float(delta),
            )
        if isinstance(raw, (list, tuple)):
            if len(raw) < 6:
                raise AvandraDataError("Array candle must contain at least 6 fields")
            delta_val = raw[6] if len(raw) > 6 else None
            return cls(
                timestamp=int(raw[0]),
                open=float(raw[1]),
                high=float(raw[2]),
                low=float(raw[3]),
                close=float(raw[4]),
                volume=float(raw[5]),
                delta=None if delta_val is None else float(delta_val),
            )
        ts = getattr(raw, "timestamp", None)
        if ts is None:
            ts = getattr(raw, "ts_utc", None)
        if ts is not None and all(hasattr(raw, field) for field in ("open", "high", "low", "close")):
            volume = getattr(raw, "volume", getattr(raw, "tick_volume", 0.0))
            delta = getattr(raw, "delta", None)
            return cls(
                timestamp=int(ts),
                open=float(getattr(raw, "open")),
                high=float(getattr(raw, "high")),
                low=float(getattr(raw, "low")),
                close=float(getattr(raw, "close")),
                volume=float(volume),
                delta=None if delta is None else float(delta),
            )
        raise AvandraDataError(f"Unsupported candle payload type: {type(raw).__name__}")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class POIZone:
    top: float
    bottom: float
    tf: str
    kind: str  # OB | FVG | OB_FVG | BREAKER
    direction: str  # BUY | SELL

    def midpoint(self) -> float:
        return (float(self.top) + float(self.bottom)) * 0.5

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class TrapInfo:
    type: str
    confidence_score: int
    probability_pct: float

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["confidence_score"] = int(out["confidence_score"])
        out["probability_pct"] = float(out["probability_pct"])
        return out


@dataclass(slots=True)
class Levels:
    asia_core: Dict[str, Optional[float]] = field(
        default_factory=lambda: {"low": None, "mid": None, "high": None}
    )
    asia_high: Optional[float] = None
    asia_low: Optional[float] = None
    liquidity_swept: Optional[float] = None
    choch_level: Optional[float] = None
    poi_zone: Optional[POIZone] = None

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        if self.poi_zone is not None:
            out["poi_zone"] = self.poi_zone.to_dict()
        return out


@dataclass(slots=True)
class Execution:
    status: str  # SET-READY | OBSERVATION | CONDITIONAL | NO-TRADE
    side: str  # BUY | SELL | NONE
    entry: Optional[float]
    sl: Optional[float]
    tp: List[Optional[float]]
    rr: Optional[float]
    risk_mode: str = "FULL"
    size_factor: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["tp"] = list(self.tp or [None, None, None])
        out["size_factor"] = float(self.size_factor)
        return out


@dataclass(slots=True)
class Metrics:
    body_ratio: float = 0.0
    body_size: float = 0.0
    atr14: float = 0.0
    vol_mult: float = 0.0
    delta_flip: str = "NO"  # CONFIRMED | NO | MISSING
    sweep_eps: float = 0.0
    eqh_bonus_applied: bool = False
    h4_zone: str = "EQUILIBRIUM"  # PREMIUM | DISCOUNT | EQUILIBRIUM
    setup_family: str = "NEUTRAL"
    trend_alignment_strength: int = 0
    direction_hint_match: bool = False

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["body_ratio"] = float(out["body_ratio"])
        out["body_size"] = float(out["body_size"])
        out["atr14"] = float(out["atr14"])
        out["vol_mult"] = float(out["vol_mult"])
        out["sweep_eps"] = float(out["sweep_eps"])
        out["trend_alignment_strength"] = int(out["trend_alignment_strength"])
        out["direction_hint_match"] = bool(out["direction_hint_match"])
        return out


@dataclass(slots=True)
class Flags:
    data_error: bool = False
    reason: str = "OK"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AvandraResult:
    asset: str
    timestamp_tehran: str
    bias: str
    killzone: str
    trap_info: TrapInfo
    levels: Levels
    execution: Execution
    metrics: Metrics
    flags: Flags

    def to_dict(self) -> Dict[str, Any]:
        return {
            "asset": str(self.asset),
            "timestamp_tehran": str(self.timestamp_tehran),
            "bias": str(self.bias),
            "killzone": str(self.killzone),
            "trap_info": self.trap_info.to_dict(),
            "levels": self.levels.to_dict(),
            "execution": self.execution.to_dict(),
            "metrics": self.metrics.to_dict(),
            "flags": self.flags.to_dict(),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)
