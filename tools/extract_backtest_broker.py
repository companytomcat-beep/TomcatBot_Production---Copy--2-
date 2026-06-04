"""One-shot: move BacktestBroker block from run_backtest.py to backtest/engine/broker.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "backtest" / "run_backtest.py"
lines = path.read_text(encoding="utf-8").splitlines(keepends=True)

broker_header = '''"""Backtest broker simulator and pending order model."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from core.order_validation import spread_price_to_points

'''

broker_body = "".join(lines[201:209] + lines[386:1461])
engine_dir = ROOT / "backtest" / "engine"
engine_dir.mkdir(parents=True, exist_ok=True)
(engine_dir / "broker.py").write_text(broker_header + broker_body, encoding="utf-8")
(engine_dir / "__init__.py").write_text(
    "from backtest.engine.broker import (\n"
    "    BacktestBroker,\n"
    "    PendingOrder,\n"
    "    COLLISION_POLICIES,\n"
    "    COLLISION_POLICY_SL_FIRST,\n"
    "    COLLISION_POLICY_TP_FIRST,\n"
    "    COLLISION_POLICY_OPEN_DISTANCE,\n"
    ")\n",
    encoding="utf-8",
)

import_block = """from backtest.engine.broker import (
    BacktestBroker,
    PendingOrder,
    COLLISION_POLICIES,
    COLLISION_POLICY_SL_FIRST,
    COLLISION_POLICY_TP_FIRST,
    COLLISION_POLICY_OPEN_DISTANCE,
    _normalize_collision_policy,
    _coerce_positive_float,
    _coerce_non_negative_float,
    _normalize_symbol_cost_map,
    _resolve_backtest_spread_inputs,
    _build_guardian_position_from_open_position,
    _normalize_setup_type,
    _normalize_setup_level_bucket,
    _make_setup_family_key,
    _resolve_signal_setup_family_key,
    _position_matches_setup_family,
    _pending_order_matches_setup_family,
)

"""

keep = lines[:201] + lines[209:386] + lines[1461:]
text = "".join(keep)
marker = "from data_layers.market_fetcher import ensure_volume\n\n\n"
if "_normalize_collision_policy" not in text:
    text = text.replace(marker, "from data_layers.market_fetcher import ensure_volume\n\n" + import_block + "\n")
path.write_text(text, encoding="utf-8")
print("ok", "run_backtest", len(text.splitlines()), "broker", len((broker_header + broker_body).splitlines()))
