"""Move backtest report builders from run_backtest.py to backtest/engine/reporting.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "backtest" / "run_backtest.py"
lines = RUN.read_text(encoding="utf-8").splitlines(keepends=True)

# 1-based inclusive ranges to move
RANGES = [(427, 431), (561, 627), (654, 1252)]

header = '''"""Backtest report building, trade serialization, and audit summaries."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

from backtest.engine.backtest_helpers import to_iso
from backtest.engine.blueprint_stats import accumulate_blueprint_stage_profile

'''

body_parts = []
for start, end in RANGES:
    body_parts.append("".join(lines[start - 1 : end]))

body = "".join(body_parts)
body = body.replace("def _safe_pct", "def safe_pct")
body = body.replace("_safe_pct(", "safe_pct(")
body = body.replace("def _trade_execution_audit_summary_path", "def trade_execution_audit_summary_path")
body = body.replace("def _build_trade_execution_audit_summary_md", "def build_trade_execution_audit_summary_md")
body = body.replace("def _build_drawdown_stats", "def build_drawdown_stats")
body = body.replace("def _streaks", "def streaks")
body = body.replace("def _compute_trade_metrics_for_slice", "def compute_trade_metrics_for_slice")
body = body.replace("def _compute_temporal_validation", "def compute_temporal_validation")
body = body.replace("def _build_report", "def build_report")
body = body.replace("def _serialize_trade_rows", "def serialize_trade_rows")
body = body.replace("_to_iso(", "to_iso(")
body = body.replace("_build_drawdown_stats(", "build_drawdown_stats(")
body = body.replace("_streaks(", "streaks(")
body = body.replace("_compute_trade_metrics_for_slice(", "compute_trade_metrics_for_slice(")

(ROOT / "backtest" / "engine" / "reporting.py").write_text(header + body, encoding="utf-8")

# Remove ranges from run_backtest (reverse order)
keep = lines[:]
for start, end in reversed(RANGES):
    keep = keep[: start - 1] + keep[end:]

text = "".join(keep)

imports = """from backtest.engine.reporting import (
    build_report,
    build_trade_execution_audit_summary_md,
    compute_temporal_validation,
    serialize_trade_rows,
    trade_execution_audit_summary_path,
)
# Re-export for tests and legacy imports
_build_report = build_report
_compute_temporal_validation = compute_temporal_validation
_serialize_trade_rows = serialize_trade_rows
_trade_execution_audit_summary_path = trade_execution_audit_summary_path
_build_trade_execution_audit_summary_md = build_trade_execution_audit_summary_md

"""

marker = "from backtest.engine.simulator import new_runtime_stats\n"
if "from backtest.engine.reporting import" not in text:
    text = text.replace(marker, marker + imports)

# Remove duplicate _accumulate_blueprint_stage_profile block if present
import re

text = re.sub(
    r"\ndef _accumulate_blueprint_stage_profile\(.*?\n    runtime_stats\[\"blueprint_stage_profile\"\] = profile\n\n\n",
    "\n\n",
    text,
    count=1,
    flags=re.DOTALL,
)

RUN.write_text(text, encoding="utf-8")
print("reporting.py lines", len((header + body).splitlines()), "run_backtest", len(text.splitlines()))
