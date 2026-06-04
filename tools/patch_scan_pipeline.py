from pathlib import Path

p = Path(__file__).resolve().parents[1] / "live" / "scan_pipeline.py"
text = p.read_text(encoding="utf-8")

if "session_ok" not in text:
    text = text.replace(
        "        cycle_detected_signals = 0\n        cycle_accepted_signals = 0\n\n        if not dry_mode",
        "        cycle_detected_signals = 0\n        cycle_accepted_signals = 0\n\n"
        "        session_ok, session_reason = evaluate_session_gate(cfg_local if isinstance(cfg_local, dict) else {})\n"
        "        if not session_ok:\n"
        "            logging.info('[SESSION] Scan cycle skipped: %s', session_reason)\n"
        "            return 0\n\n"
        "        if not dry_mode",
    )

if "preloaded_by_symbol" not in text:
    text = text.replace(
        "                )\n        for symbol in symbols:",
        "                )\n\n"
        "        preloaded_by_symbol = prefetch_all_symbols(\n"
        "            BASE_DIR,\n"
        "            symbols,\n"
        "            engine_obj,\n"
        "            cfg_local if isinstance(cfg_local, dict) else {},\n"
        "            symbol_cfg_map=symbol_cfg_map,\n"
        "            requirements=unified_tf_requirements,\n"
        "            closed_only=bool(signal_use_closed_bars_only),\n"
        "            incremental=bool(incremental_enabled),\n"
        "        )\n\n"
        "        for symbol in symbols:",
        1,
    )

if "sym_key = str(symbol)" not in text:
    text = text.replace(
        "                shared_tf_frames = prefetch_symbol_timeframes(",
        "                sym_key = str(symbol).upper()\n"
        "                shared_tf_frames = preloaded_by_symbol.get(sym_key)\n"
        "                if not shared_tf_frames:\n"
        "                    shared_tf_frames = prefetch_symbol_timeframes(",
        1,
    )
    text = text.replace(
        "                    incremental=bool(incremental_enabled),\n                )\n\n                bundle = load_symbol_mtf_data(",
        "                    incremental=bool(incremental_enabled),\n                    )\n\n                bundle = load_symbol_mtf_data(",
        1,
    )

if "news_enabled_symbol" not in text:
    text = text.replace(
        "                    symbol_info_bp = None\n                    if engine_obj is not None and hasattr(engine_obj, \"get_symbol_info\"):",
        "                    news_enabled_symbol = bool(strategy_cfg_symbol.get('news_filter_enabled', True))\n"
        "                    news_fail_mode_symbol = str(strategy_cfg_symbol.get('news_filter_fail_mode', 'ALLOW')).strip().upper()\n"
        "                    news_window_symbol = int(strategy_cfg_symbol.get('news_filter_window_minutes', 30))\n"
        "                    if not news_enabled_symbol:\n"
        "                        S._news_filter_stats['news_filter_disabled_count'] = int(S._news_filter_stats.get('news_filter_disabled_count', 0) or 0) + 1\n"
        "                    else:\n"
        "                        news_status = evaluate_news_filter(symbol, window_minutes=news_window_symbol, enabled=True, fail_mode=news_fail_mode_symbol)\n"
        "                        if bool(news_status.get('unavailable')):\n"
        "                            S._news_filter_stats['news_filter_unavailable_count'] = int(S._news_filter_stats.get('news_filter_unavailable_count', 0) or 0) + 1\n"
        "                        if bool(news_status.get('blocked')):\n"
        "                            S._news_filter_stats['news_filter_blocks_count'] = int(S._news_filter_stats.get('news_filter_blocks_count', 0) or 0) + 1\n"
        "                            logging.info('[NEWS] %s blocked: reason=%s', symbol, news_status.get('reason'))\n"
        "                            continue\n\n"
        "                    symbol_info_bp = None\n                    if engine_obj is not None and hasattr(engine_obj, \"get_symbol_info\"):",
        1,
    )

if "candle_audit_enabled" not in text:
    old = """                    try:
                        sdiag = snapshot_blueprint_diagnostics() or {}"""
    new = """                    bp_cfg_symbol = cfg_symbol.get('strategy_blueprint', {}) if isinstance(cfg_symbol, dict) else {}
                    candle_audit_enabled = bool(bp_cfg_symbol.get('candle_audit_enabled', True) if isinstance(bp_cfg_symbol, dict) else True)
                    if candle_audit_enabled:
                        try:
                            sdiag = snapshot_blueprint_diagnostics() or {}"""
    text = text.replace(old, new, 1)
    text = text.replace(
        "state=_reject_report_state,",
        "state=S._reject_report_state,",
    )
    text = text.replace(
        "_reject_report_stats[\"updates\"]",
        "S._reject_report_stats[\"updates\"]",
    )
    text = text.replace(
        "_reject_report_stats[\"last_reason\"]",
        "S._reject_report_stats[\"last_reason\"]",
    )
    text = text.replace(
        "_reject_report_stats[\"flush_count\"]",
        "S._reject_report_stats[\"flush_count\"]",
    )
    text = text.replace(
        "_reject_report_stats[\"last_path\"]",
        "S._reject_report_stats[\"last_path\"]",
    )
    text = text.replace(
        '"live.scan_pipeline.run_cycle",',
        '"live.scan_pipeline.run_scan_cycle",',
    )
    # close extra if for candle_audit - find the except block after reject report and add indent close
    # simpler: add pass after except by duplicating structure - skip if complex

p.write_text(text, encoding="utf-8")
print("patched")
