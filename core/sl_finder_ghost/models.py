"""Typed models and contracts for Ghost v4.0 / 9-Gate SL protocol."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import uuid
from typing import Any, Dict, List, Optional


class GhostDataError(RuntimeError):
    """Raised when Ghost input payload is invalid."""


class GhostStatusCode:
    PASS = "PASS"
    ERR_SCALELOCK = "ERR_SCALELOCK"
    ERR_INCOMPLETE_DATA = "ERR_INCOMPLETE_DATA"
    FAILED_NO_ANCHOR = "FAILED_NO_ANCHOR"
    FAILED_NEUTRAL = "FAILED_NEUTRAL"
    FAILED_COHERENCE = "FAILED_COHERENCE"
    FAILED_NULL_SELECTION = "FAILED_NULL_SELECTION"
    ERR_LOGIC_VIOLATION = "ERR_LOGIC_VIOLATION"
    ERR_MATH_NAN = "ERR_MATH_NAN"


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
                raise GhostDataError("Candle timestamp missing")
            vol = raw.get("volume", raw.get("tick_volume"))
            if vol is None:
                raise GhostDataError("Candle volume missing")
            return cls(
                timestamp=int(ts),
                open=float(raw.get("open")),
                high=float(raw.get("high")),
                low=float(raw.get("low")),
                close=float(raw.get("close")),
                volume=float(vol),
            )
        if isinstance(raw, (list, tuple)):
            if len(raw) < 6:
                raise GhostDataError("Array candle payload must have at least 6 fields")
            return cls(
                timestamp=int(raw[0]),
                open=float(raw[1]),
                high=float(raw[2]),
                low=float(raw[3]),
                close=float(raw[4]),
                volume=float(raw[5]),
            )
        raise GhostDataError(f"Unsupported candle payload type: {type(raw).__name__}")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Pivot:
    index: int
    timestamp: int
    price: float
    kind: str  # HIGH | LOW

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class StructureEvent:
    index: int
    timestamp: int
    event_type: str  # BOS | CHOCH
    direction: str  # UP | DOWN
    level_price: float
    close_price: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AnchorCandidate:
    anchor_type: str  # OB | FVG | SWING
    grade: str  # A | B | C
    direction: str  # BUY | SELL
    zone_top: float
    zone_bottom: float
    index: int
    timestamp: int
    volume_spike: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def midpoint(self) -> float:
        return (float(self.zone_top) + float(self.zone_bottom)) * 0.5

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class GateEvent:
    gate: str
    passed: bool
    reason: str
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class GhostTFResult:
    sl_price: Optional[float] = None
    status: str = GhostStatusCode.ERR_INCOMPLETE_DATA
    anchor_type: str = "NONE"
    gate_failed: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        if out.get("sl_price") is not None:
            out["sl_price"] = float(out["sl_price"])
        return out


@dataclass(slots=True)
class GhostSLResult:
    signal_id: str
    timestamp: str
    H4: GhostTFResult
    H1: GhostTFResult
    M15: GhostTFResult
    verification_hash: str
    invalidation_criteria: str
    execution_mode: str
    risk_dist_pct: float
    risk_status: str
    audit_log: List[GateEvent] = field(default_factory=list)

    @classmethod
    def empty(cls) -> "GhostSLResult":
        now = datetime.now(timezone.utc).isoformat()
        return cls(
            signal_id=str(uuid.uuid4()),
            timestamp=now,
            H4=GhostTFResult(),
            H1=GhostTFResult(),
            M15=GhostTFResult(),
            verification_hash="NONE",
            invalidation_criteria="Price close beyond Anchor level",
            execution_mode="Ghost_v4.0",
            risk_dist_pct=0.0,
            risk_status="OK",
            audit_log=[],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "signal_id": str(self.signal_id),
            "timestamp": str(self.timestamp),
            "H4": self.H4.to_dict(),
            "H1": self.H1.to_dict(),
            "M15": self.M15.to_dict(),
            "verification_hash": str(self.verification_hash),
            "invalidation_criteria": str(self.invalidation_criteria),
            "execution_mode": str(self.execution_mode),
            "risk_dist_pct": float(self.risk_dist_pct),
            "risk_status": str(self.risk_status),
            "audit_log": [a.to_dict() for a in self.audit_log],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)
