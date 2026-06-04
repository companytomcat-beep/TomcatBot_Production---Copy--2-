"""Structural hygiene tests after blueprint v2 merge and legacy layer removal."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]

SCAN_ROOTS = ("core", "execution_layer", "backtest", "tests", "tools", "dashboard", "data_layers", "utils")
SKIP_PATH_PARTS = ("archive", "__pycache__", ".pytest_cache", "task_manager")

LEGACY_MODULE_PREFIXES = (
    "signal_layers",
    "analytic_layers",
    "strategy_blueprint_v2",
    "core.strategy_blueprint.orchestrator",
    "core.strategy_blueprint.conflict_rules",
    "core.strategy_blueprint.state_machine",
    "core.economic_calendar",
    "execution_layer.risk_manager",
)


def _module_is_legacy(name: str) -> bool:
    mod = (name or "").strip()
    if not mod:
        return False
    if mod in LEGACY_MODULE_PREFIXES:
        return True
    return any(mod.startswith(prefix + ".") or mod == prefix for prefix in LEGACY_MODULE_PREFIXES)


def _legacy_imports_in_file(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except SyntaxError as exc:
        return [f"{path.relative_to(ROOT)}: syntax error {exc}"]
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if _module_is_legacy(node.module or ""):
                hits.append(f"{path.relative_to(ROOT)}: from {node.module}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if _module_is_legacy(alias.name):
                    hits.append(f"{path.relative_to(ROOT)}: import {alias.name}")
    return hits


def _iter_py_files():
    for root_name in SCAN_ROOTS:
        base = ROOT / root_name
        if not base.is_dir():
            continue
        for path in base.rglob("*.py"):
            parts = path.parts
            if any(skip in parts for skip in SKIP_PATH_PARTS):
                continue
            yield path


def test_no_legacy_imports_in_active_python_tree():
    offenders: list[str] = []
    for path in _iter_py_files():
        if path.name == "test_project_structure_hygiene.py":
            continue
        offenders.extend(_legacy_imports_in_file(path))
    assert not offenders, "Legacy imports found:\n" + "\n".join(offenders[:30])


def test_strategy_blueprint_fusion_modules_importable():
    modules = (
        "core.strategy_blueprint.runtime_bridge",
        "core.strategy_blueprint.fusion_runtime",
        "core.strategy_blueprint.fusion",
        "core.strategy_blueprint.fusion_contracts",
        "core.strategy_blueprint.data_bundle",
        "core.strategy_blueprint.market_structure",
        "core.strategy_blueprint.liquidity_levels",
        "core.strategy_blueprint.liquidity_sweep",
    )
    for name in modules:
        mod = importlib.import_module(name)
        assert mod is not None


def test_package_init_does_not_eagerly_import_fusion_runtime():
    """Avoid circular import: __init__ must not pull fusion_runtime."""
    path = ROOT / "core" / "strategy_blueprint" / "__init__.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
    assert "core.strategy_blueprint.fusion_runtime" not in imports
    assert not any("fusion_runtime" in name for name in imports)


def test_runtime_bridge_maps_removed_engine_versions(monkeypatch):
    from core.strategy_blueprint import runtime_bridge as rb

    def fake_v2(**kwargs):
        return [], None, {"engine_version": "v2"}

    monkeypatch.setattr(rb, "generate_blueprint_signals_v2", fake_v2)
    cfg = {"strategy_blueprint": {"enabled": True, "engine_version": "v1"}}
    rb.generate_runtime_signals(
        symbol="EURUSD",
        frames_by_tf={"M15": pd.DataFrame({"time": [1], "open": [1], "high": [1], "low": [1], "close": [1]})},
        cfg=cfg,
    )
    assert rb.snapshot_blueprint_diagnostics()["engine_version"] == "v2_active"


def test_data_bundle_tf_cache_does_not_raise():
    from datetime import datetime, timedelta, timezone

    from core.strategy_blueprint.data_bundle import build_data_bundle

    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    frames = {
        "M15": pd.DataFrame(
            {
                "time": [start + timedelta(minutes=15 * i) for i in range(5)],
                "open": [1.0] * 5,
                "high": [1.01] * 5,
                "low": [0.99] * 5,
                "close": [1.0] * 5,
                "tick_volume": [100] * 5,
            }
        )
    }
    bundle = build_data_bundle(symbol="EURUSD", frames_by_tf=frames, cfg={})
    bundle2 = build_data_bundle(symbol="EURUSD", frames_by_tf=frames, cfg={})
    assert bundle.asset == bundle2.asset == "EURUSD"
    assert "M15" in bundle.timeframes


def test_market_structure_and_liquidity_helpers_smoke():
    from core.strategy_blueprint.liquidity_levels import find_equal_levels
    from core.strategy_blueprint.liquidity_sweep import check_liquidity_sweep
    from core.strategy_blueprint.market_structure import detect_structure, identify_swings

    df = pd.DataFrame(
        {
            "open": [1.0, 1.01, 1.02, 1.01, 1.03],
            "high": [1.02, 1.03, 1.04, 1.03, 1.05],
            "low": [0.98, 0.99, 1.0, 0.99, 1.01],
            "close": [1.01, 1.02, 1.03, 1.02, 1.04],
            "volume": [100, 110, 120, 105, 130],
        }
    )
    swings = identify_swings(df, window=1)
    assert isinstance(swings, list)
    struct = detect_structure(df, swings)
    assert "state" in struct
    eq = find_equal_levels(df, swings, atr_multiplier=0.5)
    assert "eqh" in eq and "eql" in eq
    if swings:
        lvl = swings[0]["price"]
        sw = check_liquidity_sweep(df, lvl, "bullish", min(2, len(df) - 1))
        assert "swept" in sw


def test_main_module_imports_without_legacy_layers():
    import main  # noqa: F401

    assert main is not None


def test_news_filter_package_imports():
    mod = importlib.import_module("core.news_filter")
    assert hasattr(mod, "evaluate_news_filter")


def test_no_utf8_bom_in_core_python_sources():
    """BOM at file start can break ast.parse and some tooling."""
    bom_files: list[str] = []
    core_dir = ROOT / "core"
    for path in core_dir.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        raw = path.read_bytes()[:3]
        if raw == b"\xef\xbb\xbf":
            bom_files.append(str(path.relative_to(ROOT)))
    assert not bom_files, "UTF-8 BOM found in:\n" + "\n".join(bom_files[:40])
