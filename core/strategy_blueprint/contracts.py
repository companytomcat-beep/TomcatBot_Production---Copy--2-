"""Shared contracts for Strategy Blueprint Orchestrator."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any, Dict, List, Optional, Protocol


@dataclass(slots=True)
class Candle:
    ts_utc: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    delta: Optional[float] = None


@dataclass(slots=True)
class DataBundleMeta:
    tick_size: float
    pip_size: Optional[float] = None
    timezone: str = "UTC"
    exclude_last_unclosed: bool = True
    expected_tf_seconds: Dict[str, int] = field(
        default_factory=lambda: {
            "D1": 86400,
            "H4": 14400,
            "H1": 3600,
            "M15": 900,
        }
    )


@dataclass(slots=True)
class DataBundle:
    asset: str
    timeframes: Dict[str, List[Candle]]
    meta: DataBundleMeta
    entry_price: Optional[float] = None


@dataclass(slots=True)
class ITEEResultStub:
    tes: float
    phase: str
    labels: Dict[str, str]
    data_error: bool
    choppy: bool
    uncertain_regime: bool


@dataclass(slots=True)
class AvandraResultStub:
    score: int
    status: str  # SET-READY|OBSERVATION|CONDITIONAL|NO-TRADE
    side: str  # BUY|SELL|NONE
    entry_zone: Optional[Dict[str, Any]]
    suggested_sl: Optional[float]
    tp: Optional[List[float]]
    killzone: str
    data_error: bool


@dataclass(slots=True)
class GhostSLResultStub:
    sl: Optional[float]
    risk_pct: Optional[float]
    risk_status: str  # OK|WARNING_HIGH_EXPOSURE
    data_error: bool


@dataclass(slots=True)
class WallHunterResultStub:
    pools: List[float]
    poi: List[Dict[str, Any]]
    targets: List[float]
    data_error: bool


class ITEERunner(Protocol):
    def __call__(self, data_bundle: DataBundle) -> ITEEResultStub: ...


class AvandraRunner(Protocol):
    def __call__(self, data_bundle: DataBundle) -> AvandraResultStub: ...


class GhostSLRunner(Protocol):
    def __call__(self, data_bundle: DataBundle) -> GhostSLResultStub: ...


class WallHunterRunner(Protocol):
    def __call__(self, data_bundle: DataBundle) -> WallHunterResultStub: ...


@dataclass(slots=True)
class UnifiedSetup:
    asset: str
    ts_utc: int
    state: str
    side: str
    entry: Optional[float]
    entry_zone: Optional[Dict[str, Any]]
    sl: Optional[float]
    tp: List[Optional[float]]
    rr: Optional[float]
    size_factor: float
    modules: Dict[str, Any]
    vetoes: Dict[str, bool]
    reasons: List[str]
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)


def neutral_itee_stub() -> ITEEResultStub:
    return ITEEResultStub(
        tes=0.0,
        phase="NEUTRAL",
        labels={"D1": "RANGE", "H4": "RANGE", "H1": "RANGE"},
        data_error=False,
        choppy=False,
        uncertain_regime=False,
    )


def neutral_avandra_stub() -> AvandraResultStub:
    return AvandraResultStub(
        score=0,
        status="OBSERVATION",
        side="NONE",
        entry_zone=None,
        suggested_sl=None,
        tp=None,
        killzone="NONE",
        data_error=False,
    )


def neutral_ghost_sl_stub() -> GhostSLResultStub:
    return GhostSLResultStub(
        sl=None,
        risk_pct=None,
        risk_status="OK",
        data_error=False,
    )


def neutral_wall_hunter_stub() -> WallHunterResultStub:
    return WallHunterResultStub(
        pools=[],
        poi=[],
        targets=[],
        data_error=False,
    )


__all__ = [
    "Candle",
    "DataBundleMeta",
    "DataBundle",
    "ITEEResultStub",
    "AvandraResultStub",
    "GhostSLResultStub",
    "WallHunterResultStub",
    "ITEERunner",
    "AvandraRunner",
    "GhostSLRunner",
    "WallHunterRunner",
    "UnifiedSetup",
    "neutral_itee_stub",
    "neutral_avandra_stub",
    "neutral_ghost_sl_stub",
    "neutral_wall_hunter_stub",
]
