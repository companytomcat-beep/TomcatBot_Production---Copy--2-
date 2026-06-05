"""Rich contracts for blueprint v2 fusion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(slots=True)
class EntryZone:
    top: float
    bottom: float
    source: str

    def midpoint(self) -> float:
        return (float(self.top) + float(self.bottom)) * 0.5

    def contains(self, value: float) -> bool:
        low = min(float(self.top), float(self.bottom))
        high = max(float(self.top), float(self.bottom))
        return low <= float(value) <= high

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ITEEContext:
    data_error: bool
    blocked: bool
    permission_state: str
    blocking_reason: str
    regime_class: str
    allowed_side: str
    combined_bias: str
    entry_reason: str
    trend_phase: str
    tes: float
    reversal_zones: List[Dict[str, Any]] = field(default_factory=list)
    raw: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out.pop("raw", None)
        return out


@dataclass(slots=True)
class AvandraContext:
    data_error: bool
    executable: bool
    status: str
    side: str
    entry: Optional[float]
    entry_zone: Optional[EntryZone]
    sl: Optional[float]
    tp: List[Optional[float]]
    killzone: str
    h4_zone: str
    score: int
    setup_family: str
    trend_alignment_strength: int
    size_factor: float
    reason: str
    raw: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["entry_zone"] = self.entry_zone.to_dict() if self.entry_zone is not None else None
        out.pop("raw", None)
        return out


@dataclass(slots=True)
class GhostStopCandidate:
    timeframe: str
    sl: float
    anchor_type: str
    status: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class GhostContext:
    data_error: bool
    hard_fail: bool
    blocking_reason: str
    selected_sl: Optional[float]
    selected_tf: str
    candidates: List[GhostStopCandidate] = field(default_factory=list)
    raw: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "data_error": bool(self.data_error),
            "hard_fail": bool(self.hard_fail),
            "blocking_reason": str(self.blocking_reason),
            "selected_sl": None if self.selected_sl is None else float(self.selected_sl),
            "selected_tf": str(self.selected_tf),
            "candidates": [c.to_dict() for c in self.candidates],
        }


@dataclass(slots=True)
class WallTarget:
    price: float
    source: str
    target_type: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class WallContext:
    data_error: bool
    strong_path: bool
    blocking_reason: str
    projected_target: Optional[float]
    projected_path: str
    targets: List[WallTarget] = field(default_factory=list)
    raw: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "data_error": bool(self.data_error),
            "strong_path": bool(self.strong_path),
            "blocking_reason": str(self.blocking_reason),
            "projected_target": None if self.projected_target is None else float(self.projected_target),
            "projected_path": str(self.projected_path),
            "targets": [t.to_dict() for t in self.targets],
        }


@dataclass(slots=True)
class FusionContext:
    symbol: str
    ts_utc: int
    itee: ITEEContext
    avandra: AvandraContext
    ghost: GhostContext
    wall: WallContext

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": str(self.symbol),
            "ts_utc": int(self.ts_utc),
            "itee": self.itee.to_dict(),
            "avandra": self.avandra.to_dict(),
            "ghost": self.ghost.to_dict(),
            "wall": self.wall.to_dict(),
        }


@dataclass(slots=True)
class FusionSetup:
    status: str
    symbol: str
    ts_utc: int
    side: str
    regime_class: str
    entry: Optional[float]
    entry_zone: Optional[EntryZone]
    sl: Optional[float]
    sl_source: str
    tp: List[Optional[float]]
    tp_sources: List[str]
    rr: Optional[float]
    size_factor: float
    reasons: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": str(self.status),
            "symbol": str(self.symbol),
            "ts_utc": int(self.ts_utc),
            "side": str(self.side),
            "regime_class": str(self.regime_class),
            "entry": None if self.entry is None else float(self.entry),
            "entry_zone": self.entry_zone.to_dict() if self.entry_zone is not None else None,
            "sl": None if self.sl is None else float(self.sl),
            "sl_source": str(self.sl_source),
            "tp": [None if x is None else float(x) for x in list(self.tp or [])],
            "tp_sources": [str(x) for x in list(self.tp_sources or [])],
            "rr": None if self.rr is None else float(self.rr),
            "size_factor": float(self.size_factor),
            "reasons": list(self.reasons or []),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(slots=True)
class FusionDiagnostics:
    engine_version: str
    context: FusionContext
    setup: FusionSetup
    emitted_signal_snapshot: Dict[str, Any] = field(default_factory=dict)
    shadow_diff: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "engine_version": str(self.engine_version),
            "context": self.context.to_dict(),
            "setup": self.setup.to_dict(),
            "emitted_signal_snapshot": dict(self.emitted_signal_snapshot or {}),
            "shadow_diff": dict(self.shadow_diff or {}),
        }
