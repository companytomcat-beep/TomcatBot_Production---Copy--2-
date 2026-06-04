"""Per-symbol runtime config cache for backtest bar loop."""
from __future__ import annotations

from typing import Any, Dict

from backtest.engine.backtest_helpers import resolve_risk_percent
from backtest.engine.sim_env import BacktestSimEnv


def build_runtime_cfg_for_symbol(env: BacktestSimEnv, symbol: str) -> Dict[str, Any]:
        sym_key = str(symbol).upper()
        cached = env.symbol_runtime_cfg_cache.get(sym_key)
        if cached is not None:
            return cached
        cfg_symbol = env.symbol_cfg_map.get(sym_key, env.cfg if isinstance(env.cfg, dict) else {})
        strategy_cfg_symbol = cfg_symbol.get("strategy", {}) if isinstance(cfg_symbol, dict) else {}
        risk_cfg_symbol = cfg_symbol.get("risk", {}) if isinstance(cfg_symbol, dict) else {}
        execution_cfg_symbol = cfg_symbol.get("execution", {}) if isinstance(cfg_symbol, dict) else {}
        raw_scale_in_conf = strategy_cfg_symbol.get("scale_in_min_confidence", 85.0)
        raw_scale_in_bars = strategy_cfg_symbol.get("scale_in_min_bars_since_last_entry", 8)
        runtime_cfg = {
            "cfg_symbol": cfg_symbol,
            "strategy_cfg_symbol": strategy_cfg_symbol,
            "risk_cfg_symbol": risk_cfg_symbol,
            "execution_cfg_symbol": execution_cfg_symbol,
            "dedup_enabled_symbol": bool(strategy_cfg_symbol.get("signal_dedup_enabled", env.dedup_enabled)),
            "dedup_cooldown_bars_symbol": max(
                1,
                int(strategy_cfg_symbol.get("signal_dedup_cooldown_bars", env.dedup_cooldown_bars)),
            ),
            "max_same_symbol_side_positions": max(
                1,
                int(strategy_cfg_symbol.get("max_same_symbol_side_positions", 1) or 1),
            ),
            "max_pending_same_symbol_side_orders": max(
                1,
                int(strategy_cfg_symbol.get("max_pending_same_symbol_side_orders", 1) or 1),
            ),
            "scale_in_min_confidence": 85.0 if raw_scale_in_conf is None else float(raw_scale_in_conf),
            "scale_in_min_bars_since_last_entry": max(0, int(8 if raw_scale_in_bars is None else raw_scale_in_bars)),
            "scale_in_require_existing_profit": bool(
                strategy_cfg_symbol.get("scale_in_require_existing_profit", False)
            ),
            "scale_in_min_unrealized_r": float(
                strategy_cfg_symbol.get("scale_in_min_unrealized_r", 0.0) or 0.0
            ),
            "dedup_bucket_atr_mult_symbol": float(
                strategy_cfg_symbol.get("signal_dedup_atr_bucket_mult", env.dedup_bucket_atr_mult)
            ),
            "setup_invalidation_enabled_symbol": bool(
                strategy_cfg_symbol.get("env.setup_invalidation_enabled", env.setup_invalidation_enabled)
            ),
            "setup_invalidation_move_atr_mult_symbol": float(
                strategy_cfg_symbol.get("env.setup_invalidation_move_atr_mult", env.setup_invalidation_move_atr_mult)
            ),
            "setup_invalidation_apply_market_symbol": bool(
                strategy_cfg_symbol.get(
                    "env.setup_invalidation_apply_on_scheduled_market_orders",
                    env.setup_invalidation_apply_on_scheduled_market_orders,
                )
            ),
            "rr_quality_guard_enabled_symbol": bool(
                strategy_cfg_symbol.get("env.rr_quality_guard_enabled", env.rr_quality_guard_enabled)
            ),
            "min_rr_quality_floor_symbol": float(
                strategy_cfg_symbol.get("env.min_rr_quality_floor", env.min_rr_quality_floor) or 0.0
            ),
            "max_lot_cap_cfg_symbol": float(risk_cfg_symbol.get("max_lot_cap", env.max_lot_cap_cfg) or env.max_lot_cap_cfg),
            "min_volume_policy_cfg_symbol": str(
                risk_cfg_symbol.get("min_volume_policy", env.min_volume_policy_cfg)
            ).strip().upper(),
            "max_risk_mult_rounding_cfg_symbol": float(
                risk_cfg_symbol.get("max_risk_multiplier_when_rounding", env.max_risk_mult_rounding_cfg)
                or env.max_risk_mult_rounding_cfg
            ),
            "max_spread_cfg_symbol": float(risk_cfg_symbol.get("max_spread", env.max_spread_cfg) or 0.0),
            "min_sl_spread_ratio_cfg_symbol": float(
                risk_cfg_symbol.get("min_sl_spread_ratio", env.min_sl_spread_ratio_cfg) or 0.0
            ),
            "auto_adjust_sl_for_spread_cfg_symbol": bool(
                risk_cfg_symbol.get("auto_adjust_sl_for_spread", env.auto_adjust_sl_for_spread_cfg)
            ),
            "atr_window_symbol": int(execution_cfg_symbol.get("env.atr_window", env.atr_window)),
            "risk_percent_symbol": resolve_risk_percent(cfg_symbol if isinstance(cfg_symbol, dict) else {}),
            "trail_atr_multiplier_symbol": float(
                execution_cfg_symbol.get("env.trail_atr_multiplier", env.trail_atr_multiplier)
            ),
            "partial_tp_pct_symbol": float(execution_cfg_symbol.get("env.partial_tp_pct", env.partial_tp_pct)),
            "partial_rr_symbol": float(execution_cfg_symbol.get("env.partial_rr", env.partial_rr)),
            "be_enabled_symbol": bool(execution_cfg_symbol.get("env.be_enabled", env.be_enabled)),
            "be_trigger_rr_symbol": float(execution_cfg_symbol.get("env.be_trigger_rr", env.be_trigger_rr)),
            "be_offset_ticks_symbol": int(execution_cfg_symbol.get("env.be_offset_ticks", env.be_offset_ticks)),
            "trailing_enabled_symbol": bool(execution_cfg_symbol.get("env.trailing_enabled", env.trailing_enabled)),
            "trailing_start_rr_symbol": float(
                execution_cfg_symbol.get("env.trailing_start_rr", env.trailing_start_rr)
            ),
            "trailing_step_rr_symbol": float(execution_cfg_symbol.get("env.trailing_step_rr", env.trailing_step_rr)),
            "time_mgmt_cfg_symbol": {
                "time_mgmt_enabled": bool(
                    execution_cfg_symbol.get("time_mgmt_enabled", env.time_mgmt_cfg.get("time_mgmt_enabled", False))
                ),
                "time_mgmt_entry_tf_only": bool(
                    execution_cfg_symbol.get(
                        "time_mgmt_entry_tf_only", env.time_mgmt_cfg.get("time_mgmt_entry_tf_only", True)
                    )
                ),
                "time_mgmt_grace_bars": int(
                    execution_cfg_symbol.get("time_mgmt_grace_bars", env.time_mgmt_cfg.get("time_mgmt_grace_bars", 12))
                ),
                "time_mgmt_protection_bars": int(
                    execution_cfg_symbol.get(
                        "time_mgmt_protection_bars", env.time_mgmt_cfg.get("time_mgmt_protection_bars", 24)
                    )
                ),
                "time_mgmt_hard_bars": int(
                    execution_cfg_symbol.get("time_mgmt_hard_bars", env.time_mgmt_cfg.get("time_mgmt_hard_bars", 48))
                ),
                "time_mgmt_allow_loss_exit": bool(
                    execution_cfg_symbol.get(
                        "time_mgmt_allow_loss_exit", env.time_mgmt_cfg.get("time_mgmt_allow_loss_exit", False)
                    )
                ),
                "time_mgmt_max_loss_r_multiple": float(
                    execution_cfg_symbol.get(
                        "time_mgmt_max_loss_r_multiple",
                        env.time_mgmt_cfg.get("time_mgmt_max_loss_r_multiple", 0.2),
                    )
                ),
                "time_mgmt_min_progress_r": float(
                    execution_cfg_symbol.get(
                        "time_mgmt_min_progress_r", env.time_mgmt_cfg.get("time_mgmt_min_progress_r", 0.2)
                    )
                ),
            },
            "verbose_management_logs_symbol": bool(
                execution_cfg_symbol.get("env.verbose_management_logs", env.verbose_management_logs)
            ),
        }
        env.symbol_runtime_cfg_cache[sym_key] = runtime_cfg
        return runtime_cfg
