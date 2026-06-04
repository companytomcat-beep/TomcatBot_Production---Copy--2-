# نقشه‌های کامل پروژه (بر اساس کد)

این سند چهار نوع نمودار را پوشش می‌دهد:
1) مسیر داده تا معامله (مایند مپ و تایم‌لاین)
2) ارتباط بین فایل‌ها و ماژول‌ها (مایند مپ و تایم‌لاین)
3) ورودی/خروجی ماژول‌ها و فایل‌های اجرایی
4) نقشه کامل فایل‌ها برای شناسایی بخش‌های اضافی

## دامنه و فرض‌ها
- نقشه کامل فایل‌ها شامل تمام فایل‌های منبع، تنظیمات، مستندات، ابزار و آزمون‌ها است.
- پوشه‌های خروجی و داده‌های حجیم به‌صورت خلاصه در انتهای سند آمده‌اند تا نمودار خوانا بماند.
- اگر خواستی همین پوشه‌های خروجی هم با جزئیات ریز در نمودار بیاید، اضافه می‌کنم.

---

## ۱) مایند مپ مسیر داده تا معامله

```mermaid
mindmap
  مسیر داده تا معامله
    ورود داده
      data_layers/market_fetcher.py
      core/mt5_connector.py
      core/data_engine.py
      core/mtf_utils.py
    پاکسازی و هم‌ترازی
      core/itee/alignment.py
      core/avandra_v9/indicators.py
      core/sl_finder_ghost/indicators.py
      core/wall_hunter/indicators.py
    بلوپرینت (فیوژن v2)
      core/strategy_blueprint/runtime_bridge.py
      core/strategy_blueprint/fusion_runtime.py
      core/strategy_blueprint/fusion.py
      core/strategy_blueprint/data_bundle.py
    ماژول‌های تحلیل
      ITEE
        core/itee/engine.py
        core/itee/pivots.py
        core/itee/mtf.py
      AVANDRA
        core/avandra_v9/engine.py
        core/avandra_v9/pivots.py
        core/avandra_v9/poi.py
        core/avandra_v9/trap_engine.py
      Ghost SL
        core/sl_finder_ghost/protocol.py
        core/sl_finder_ghost/anchors.py
        core/sl_finder_ghost/pivots.py
        core/sl_finder_ghost/bias.py
      Wall Hunter
        core/wall_hunter/engine.py
        core/wall_hunter/pivots.py
        core/wall_hunter/structure.py
        core/wall_hunter/ob_fvg.py
        core/wall_hunter/sweeps.py
    ریسک و اعتبارسنجی
      core/order_validation.py
      core/position_sizing.py
      core/portfolio_risk.py
      core/regime_gate.py
      execution_layer/trade_guardian.py
    بک‌تست (موتور ماژولار)
      backtest/run_backtest.py
      backtest/engine/bar_loop.py
      backtest/engine/broker.py
    زنده (تجزیه‌شده)
      main.py
      live/scan_pipeline.py
      live/trade_lifecycle.py
    اجرا و مدیریت معامله
      execution_layer/time_management.py
      execution_layer/dry_order_executor.py
      core/state_manager.py
```

---

## ۲) تایم‌لاین مسیر داده تا معامله

```mermaid
flowchart TD
  A[گرفتن داده خام<br/>data_layers/market_fetcher.py] --> B[پاکسازی و هم‌ترازی تایم‌فریم‌ها<br/>core/mtf_utils.py + core/itee/alignment.py]
  B --> C[ساخت باندل داده و متادیتا<br/>core/strategy_blueprint/contracts.py]
  C --> D[اجرای ماژول‌ها<br/>ITEE + AVANDRA + Ghost + Wall]
  D --> E[قوانین تضاد و اندازه حجم<br/>core/strategy_blueprint/conflict_rules.py]
  E --> F[ماشین حالت و تصمیم نهایی<br/>core/strategy_blueprint/state_machine.py]
  F --> G[تولید سیگنال اجرایی<br/>core/strategy_blueprint/runtime_bridge.py]
  G --> H[اعتبارسنجی سفارش و کنترل ریسک<br/>core/order_validation.py + execution_layer/trade_guardian.py]
  H --> I[ارسال سفارش / شبیه‌سازی اجرا<br/>execution_layer/risk_manager.py + execution_layer/dry_order_executor.py]
  I --> J[مدیریت معامله پس از ورود<br/>execution_layer/time_management.py]
```

---

## ۳) مایند مپ ارتباط بین فایل‌ها و ماژول‌ها (نمای مفهومی)

```mermaid
mindmap
  ارتباط ماژول‌ها و فایل‌ها
    ورودی‌ها و اجرا
      main.py
      main_dry_run_pipeline.py
      backtest/run_backtest.py
    پیکربندی
      config/config.yaml
      core/config_loader.py
      core/symbol_profiles.py
    هسته بلوپرینت
      core/strategy_blueprint/runtime_bridge.py
      core/strategy_blueprint/orchestrator.py
      core/strategy_blueprint/conflict_rules.py
      core/strategy_blueprint/state_machine.py
      core/strategy_blueprint/validation.py
    ماژول‌های تحلیل
      core/itee/*
      core/avandra_v9/*
      core/sl_finder_ghost/*
      core/wall_hunter/*
    لایه ریسک و اجرا
      core/order_validation.py
      core/position_sizing.py
      core/portfolio_risk.py
      execution_layer/trade_guardian.py
      execution_layer/time_management.py
    داده و اتصال
      core/data_engine.py
      core/mt5_connector.py
      core/mt5_manager.py
      data_layers/market_fetcher.py
    ابزارها و گزارش
      tools/*
      docs/*
      documentation/*
      task_manager/*
      tests/*
```

---

## ۴) تایم‌لاین ارتباط فایل‌ها و ماژول‌ها (مسیر اجرا)

```mermaid
flowchart TD
  subgraph زنده
    L1[main.py] --> L2[core/data_engine.py]
    L2 --> L3[core/mtf_utils.py]
    L3 --> L4[core/strategy_blueprint/runtime_bridge.py]
    L4 --> L5[core/strategy_blueprint/orchestrator.py]
    L5 --> L6[core/itee/engine.py]
    L5 --> L7[core/avandra_v9/engine.py]
    L5 --> L8[core/sl_finder_ghost/protocol.py]
    L5 --> L9[core/wall_hunter/engine.py]
    L4 --> L10[core/order_validation.py]
    L10 --> L11[execution_layer/trade_guardian.py]
    L11 --> L12[execution_layer/risk_manager.py]
    L12 --> L13[execution_layer/time_management.py]
  end
  subgraph بک‌تست
    B1[backtest/run_backtest.py] --> B2[core/mtf_utils.py]
    B2 --> B3[core/strategy_blueprint/runtime_bridge.py]
    B3 --> B4[execution_layer/dry_order_executor.py]
    B4 --> B5[گزارش‌ها و خروجی‌ها]
  end
  subgraph خشک‌ران
    D1[main_dry_run_pipeline.py] --> D2[core/strategy_blueprint/runtime_bridge.py]
  end
```

---

## ۵) نمودار ورودی/خروجی ماژول‌ها و فایل‌های اجرایی

```mermaid
flowchart LR
  subgraph ورودی_خروجی_اجرایی
    E1[main.py<br/>ورودی: پیکربندی + داده زنده<br/>خروجی: سیگنال/سفارش] 
    E2[main_dry_run_pipeline.py<br/>ورودی: پیکربندی + داده آزمایشی<br/>خروجی: گزارش] 
    E3[backtest/run_backtest.py<br/>ورودی: داده ثابت + پیکربندی<br/>خروجی: نتایج بک‌تست]
  end

  subgraph ITEE
    I1[ورودی: کندل‌های D1/H4/H1 + تنظیمات]
    I2[خروجی: سوگیری چندتایم‌فریم + سوینگ + ساختار + پرچم‌ها]
  end

  subgraph AVANDRA
    A1[ورودی: H4/H1/M15 + دلتا/ATR + تنظیمات]
    A2[خروجی: وضعیت + امتیاز + ناحیه ورود + حدضرر/اهداف]
  end

  subgraph Ghost_SL
    G1[ورودی: H4/H1/M15 + قیمت ورود + اندازه تیک]
    G2[خروجی: حدضرر + وضعیت ریسک + گیت‌های رد/قبول]
  end

  subgraph Wall_Hunter
    W1[ورودی: H4 + اندازه پیپ + ATR]
    W2[خروجی: سطوح نقدینگی + اهداف + ساختار]
  end

  subgraph Blueprint
    B1[ورودی: باندل داده + خروجی ماژول‌ها + پیکربندی]
    B2[خروجی: سیگنال نهایی + وضعیت معامله + دلایل رد]
  end

  subgraph Risk_Execution
    R1[ورودی: سیگنال + پورتفو + قوانین ریسک]
    R2[خروجی: سفارش/رد + مدیریت معامله]
  end
```

---

## ۶) نقشه کامل فایل‌ها (منبع/تنظیمات/آزمون/ابزار/مستندات)

```mermaid
mindmap
  پروژه
    .env
    .env.example
    .gitignore
    .obsidian
      app.json
      appearance.json
      core-plugins.json
      workspace.json
    .vscode
      settings.json
    AGENTS.md
    analytic_layers
      __init__.py
      gap_engine.py
      liquidity_finder.py
      structure_analyzer.py
    backtest
      collision_logger.py
      collision_sensitivity.py
      multi_window_evaluator.py
      README.md
      run_backtest.py
    bot_data.db
    bot_state.db
    config
      __init__.py
      backups
        config_20260220_095306.yaml
      config.yaml
      config.yaml.pre_curated
      config.yaml.pre_tune_backup
      config.yaml.pre_tune_backup2
      config.yaml.pre_tune_backup3
      config.yaml.pre_tune_backup4
      config.yaml.pre_tune_backup5
      config.yaml.pre_tune_backup6
      config.yaml.r2bak
      config.yaml.r2winnerbak
      config.yaml.r3_56d_backup
      config.yaml.r3_56d_backup2
      config.yaml.session_combo_backup
      config.yaml.session_matrix_backup
      profiles
        avandra_real_check.yaml
        baseline_15.yaml
        baseline_current.yaml
        baseline_pack.yaml
        blueprint_tune_control.yaml
        blueprint_tune_relaxed_state.yaml
        blueprint_tune_scalein2.yaml
        blueprint_tune_scalein2_balanced.yaml
        blueprint_tune_scalein2_loose.yaml
        blueprint_tune_scalein2_open8.yaml
        blueprint_tune_scalein2_profit.yaml
        blueprint_tune_throughput_safe.yaml
        cost_model_calibrated_fx_xau.yaml
        cost_model_zero.yaml
        dashboard_alert_rules.yaml
        demo_balanced.yaml
        ghost_real_eurusd.yaml
        ghost_real_usdjpy.yaml
        ghost_real_xauusd.yaml
        institutional
          institutional_aggressive.yaml
          institutional_balanced.yaml
          institutional_strict.yaml
        itee_shadow_validation.yaml
        itee_shadow_validation_window20.yaml
        oos_gate.yaml
        profiled_15.yaml
        release_gate.yaml
        strategy_blueprint_primary_smoke.yaml
        symbol_profile_template.yaml
        symbol_profiles_suggested.yaml
        tuning
          aggressive_controlled.yaml
          balanced_safe.yaml
          balanced_safe_v2.yaml
          baseline.yaml
          baseline_curated_7d.yaml
          e502_balanced_two_sided_rehab.yaml
          profit_focus_v1.yaml
          profit_focus_v2.yaml
          quality_risk_safe.yaml
          quality_risk_safe_no_time_mgmt.yaml
          quality_strict.yaml
          rr_full_tp.yaml
          rr_preserve_safe.yaml
        wall_hunter_smoke.yaml
    core
      __init__.py
      async_runtime.py
      avandra_v9
        __init__.py
        asia_core.py
        engine.py
        indicators.py
        integration.py
        models.py
        pivots.py
        poi.py
        sessions.py
        telemetry.py
        timezones.py
        trap_engine.py
      colored_logger.py
      config_loader.py
      data_engine.py
      database_manager.py
      economic_calendar.py
      exception_hygiene.py
      execution_drift.py
      itee
        __init__.py
        alignment.py
        engine.py
        engines_mid.py
        engines_mse.py
        engines_stem.py
        engines_veff.py
        engines_vrsd.py
        indicators.py
        integration.py
        models.py
        mtf.py
        pivots.py
        telemetry.py
      live_promotion_guard.py
      mt5_connector.py
      mt5_manager.py
      mtf_utils.py
      orchestrator.py
      order_validation.py
      portfolio_risk.py
      position_sizing.py
      promotion_gate.py
      regime_gate.py
      reject_report.py
      risk_brake.py
      runtime_control.py
      signal_dedup.py
      signal_models.py
      sl_finder_ghost
        __init__.py
        anchors.py
        bias.py
        engine.py
        eq_levels.py
        indicators.py
        integration.py
        models.py
        pivots.py
        protocol.py
        telemetry.py
      startup_manager.py
      state_manager.py
      strategy_blueprint
        __init__.py
        conflict_rules.py
        contracts.py
        orchestrator.py
        runtime_bridge.py
        state_machine.py
        telemetry.py
        validation.py
      symbol_profiles.py
      volatility_analyzer.py
      wall_hunter
        __init__.py
        engine.py
        indicators.py
        integration.py
        liquidity.py
        models.py
        ob_fvg.py
        pivots.py
        structure.py
        sweeps.py
        telemetry.py
    dashboard
      __init__.py
      app.py
      services.py
      static
        app.js
        index.html
        style.css
    data_layers
      __init__.py
      market_fetcher.py
    docs
      avandra_v9_spec.md
      avandra_v9_task_board.md
      baseline_pack.md
      blueprint_funnel_optimization.md
      buy_side_diagnostics_20260223.md
      buy_side_root_cause_fix_20260223.md
      codex_status_report.md
      config_contracts_matrix.md
      continuous_optimization_task_board.md
      daily_reject_analysis.md
      dashboard_actionable_alerts.md
      dashboard_setup.md
      e502_buy_side_rehabilitation_report.md
      exception_hygiene_hot_paths.md
      execution_audit_continuous.md
      execution_cost_calibration.md
      execution_physics_bug_report.md
      feature_activation_report.md
      feature_catalog_detailed.md
      gates_schema_compat.md
      ghost_sl_finder_spec.md
      ghost_sl_finder_task_board.md
      institutional_100_taskboard_v2.md
      institutional_100_validation_round1.json
      institutional_100_validation_round1.md
      institutional_critical_taskboard_v3.md
      institutional_profile_migration.md
      institutional_upgrade_taskboard.md
      itee_golden_alignment.md
      itee_spec.md
      itee_task_board.md
      oos_walk_forward_gate.md
      phase_time_mgmt_age_fix.md
      phase2_confirmation.md
      phase3_confirmation.md
      phase4_confirmation.md
      phase5_confirmation.md
      phase6_confirmation.md
      phaseA_sell_engine_confirmation.md
      phaseB_confirm_tf_confirmation.md
      phaseC_sweep_fix_confirmation.md
      phaseD_validation_confirmation.md
      phaseE_min_volume_policy_confirmation.md
      phaseF_trade_management_confirmation.md
      phaseFIX_fill_reanchor_confirmation.md
      phaseG_dedup_invalidation_confirmation.md
      phaseH_operational_controls_confirmation.md
      phaseLOGSIG_signal_detect_logging.md
      phaseNF_news_filter_disable_confirmation.md
      phaseS1_stability_confirmation.md
      phaseS2_stability_confirmation.md
      phaseS3_release_hygiene_confirmation.md
      phaseS4A_dxy_context_confirmation.md
      phaseS4B_liquidity_fallback_confirmation.md
      phaseS4C_exception_hygiene_confirmation.md
      phaseTM_time_management_confirmation.md
      pre_demo_readiness_report.md
      profit_profile_20260223.md
      profit_stability_round2_report.md
      profit_stability_tuning_report.md
      promotion_gate_decision_latest.md
      real_account_promotion_gate.md
      real_money_readiness_scoreboard.md
      real_money_validation_protocol.md
      regression_layered_checklist.md
      release_gate.md
      runbooks
        DD_HIGH.md
        OOS_PF_LOW.md
        PF_LOW.md
        TRADE_COUNT_LOW.md
      safe_rollback_protocol.md
      scan_fix_taskboard.md
      scoring_system_discovery_report.md
      session_symbol_round3_report.md
      shadow_live_divergence.md
      single_variable_protocol.md
      strategy_blueprint.md
      strategy_blueprint_task_board.md
      symbol_profile_compare_15_report.md
      symbol_profile_workflow.md
      task0124_shared_runtime_speed_validation.md
      trade_execution_audit_summary.md
      trend_finder_taskboard.md
      wall_hunter_spec.md
      wall_hunter_task_board.md
    documentation
      BOT_ARCHITECTURE.md
      KNOWN_BUGS.md
      PROJECT_CLEANUP.md
      PROJECT_TIMELINE.md
      STRATEGY_GUIDE.md
      strategy_review
        00-active-config-map.md
        01-overview-and-current-strategy.md
        02-data-timeframes-and-flow.md
        03-blueprint-orchestrator-and-state-machine.md
        04-itee-and-avandra.md
        05-ghost-and-wall-hunter.md
        06-filters-risk-execution-and-trade-management.md
        07-live-vs-backtest.md
        08-learning-roadmap-and-editing-guide.md
        09-glossary.md
        10-strengths-weaknesses-and-overall-assessment.md
        11-module-output-usage-table.md
        12-backtest-evaluation-framework.md
        13-debugging-checklist.md
        README.md
    execution_layer
      __init__.py
      dry_order_executor.py
      risk_manager.py
      time_management.py
      trade_guardian.py
    gcm-diagnose.log
    main.py
    main_dry_run_pipeline.py
    pyrightconfig.json
    pytest.ini
    requirements.txt
    signal_layers
      __init__.py
      entry_validator.py
      sweep_detector.py
      time_filters.py
    task_manager
      done
        TASK-0001-setup-task-manager-2026-03-12_08-42-23.md
        TASK-0002-task-manager-rules-2026-03-12_08-48-00.md
        TASK-0003-rename-task-files-to-english-2026-03-12_08-51-18.md
        TASK-0100-fixed-baseline-pack-2026-03-12_09-00-09.md
        TASK-0101-release-gate-checker-2026-03-12_09-00-09.md
        TASK-0102-per-symbol-profile-workflow-2026-03-12_09-00-09.md
        TASK-0103-daily-reject-analysis-2026-03-12_09-00-09.md
        TASK-0104-single-variable-protocol-2026-03-12_09-00-09.md
        TASK-0105-oos-walk-forward-gate-2026-03-12_09-00-09.md
        TASK-0106-execution-audit-continuous-2026-03-12_09-00-09.md
        TASK-0107-shadow-live-divergence-2026-03-12_09-00-09.md
        TASK-0108-safe-rollback-tags-2026-03-12_09-00-09.md
        TASK-0109-dashboard-actionable-alerts-2026-03-12_09-00-09.md
        TASK-0110-wire-post-backtest-analytics-and-commit-2026-03-12_09-41-16.md
        TASK-0111-fix-time-mgmt-age-bars-and-hard-limit-false-close-2026-03-12_10-43-08.md
        TASK-0112-fix-release-and-oos-gate-schema-compat-2026-03-12_10-43-08.md
        TASK-0113-stabilize-itee-golden-fixture-mse-2026-03-12_10-43-08.md
        TASK-0114-exception-hygiene-hot-path-hardening-2026-03-12_10-43-08.md
        TASK-0115-blueprint-funnel-diagnosis-and-gating-tune-2026-03-12_10-43-08.md
        TASK-0116-statistical-validation-pack-for-real-money-2026-03-12_10-43-08.md
        TASK-0117-execution-cost-model-realism-calibration-2026-03-12_10-43-08.md
        TASK-0118-config-contracts-and-feature-flag-clarity-2026-03-12_10-43-08.md
        TASK-0119-real-money-readiness-scoreboard-and-governance-2026-03-12_10-43-08.md
        TASK-0120-task-manager-status-report-2026-03-13_02-31-50.md
        TASK-0121-execute-top-priority-open-task-2026-03-13_02-45-31.md
        TASK-0122-backtest-path-review-and-slowdown-analysis-2026-03-13_04-39-21.md
        TASK-0123-live-vs-backtest-optimization-impact-analysis-2026-03-13_06-58-46.md
        TASK-0124-optimize-shared-runtime-speed-live-and-backtest-2026-03-13_07-11-50.md
        TASK-0126-explain-codex-skills-2026-03-15_02-58-26.md
      in_progress
        TASK-0125-remove-legacy-scoring-and-ai-config-path-2026-03-14_01-09-58.md
      index.md
      roadmap-real-money-readiness-100.md
      TASK_TEMPLATE.md
      todo
        TASK-0127-technical-analysis-reference-pack-2026-03-15_06-09-58.md
    tests
      test_active_trades_thread_safety.py
      test_avandra_gap_validation.py
      test_avandra_golden_fixture.py
      test_avandra_indicators.py
      test_avandra_poi_priority.py
      test_avandra_scoring.py
      test_avandra_sessions_asia_core.py
      test_avandra_sweep_displacement_delta.py
      test_backtest_collision_policy.py
      test_backtest_execution_costs.py
      test_backtest_execution_realism.py
      test_backtest_guardian_metadata.py
      test_backtest_scalein_helpers.py
      test_backtest_side_metrics.py
      test_backtest_temporal_validation.py
      test_blueprint_conflict_rules.py
      test_blueprint_contracts.py
      test_blueprint_funnel_report_tool.py
      test_blueprint_orchestrator_stubbed.py
      test_blueprint_state_machine.py
      test_blueprint_validation.py
      test_collision_sensitivity.py
      test_colored_signal_logging.py
      test_compute_volume_rounding.py
      test_config.py
      test_config_contracts.py
      test_confirm_tf_gating.py
      test_connectivity.py
      test_data_engine_post_fill_verify.py
      test_data_fetch_retry.py
      test_database_manager.py
      test_exception_hygiene.py
      test_exception_hygiene_runtime.py
      test_execution_cost_model.py
      test_execution_drift.py
      test_ghost_anchors_grades.py
      test_ghost_eq_levels.py
      test_ghost_golden_fixture.py
      test_ghost_indicators.py
      test_ghost_pivots_bias.py
      test_ghost_protocol_gates.py
      test_incremental_fetch_count.py
      test_itee_alignment.py
      test_itee_golden_fixture.py
      test_itee_indicators.py
      test_itee_mid_veff_stem_vrsd_mse.py
      test_itee_mtf_bias.py
      test_itee_pivots_structure.py
      test_liquidity.py
      test_live_promotion_guard.py
      test_management_timeframe.py
      test_mtf_config_defaults.py
      test_mtf_data_fetch_smoke.py
      test_mtf_required_bars.py
      test_mtf_trend_state.py
      test_news_filter_fail_modes.py
      test_oos_gate_schema.py
      test_persistence.py
      test_portfolio_risk.py
      test_post_fill_reanchor.py
      test_promotion_gate.py
      test_regime_gate.py
      test_reject_report.py
      test_release_gate_schema.py
      test_risk_brake.py
      test_risk_manager.py
      test_rr_quality_guard.py
      test_signal_dedup.py
      test_spread_gate.py
      test_spread_normalization.py
      test_strategy_blueprint_runtime_bridge.py
      test_structure.py
      test_symbol_profiles.py
      test_time_management.py
      test_trade_guardian.py
      test_trade_management_rr.py
      test_unified_timeframe_prefetch.py
      test_validate_levels_buy_sell.py
      test_validation_pack_tool.py
      test_volatility.py
      test_wall_hunter_golden_fixture.py
      test_wall_hunter_indicators.py
      test_wall_hunter_ob_fvg.py
      test_wall_hunter_pivots.py
      test_wall_hunter_structure.py
      test_wall_hunter_sweeps.py
    tools
      blueprint_funnel_report.py
      build_alert_snapshot.py
      build_execution_audit_digest.py
      check_oos_walk_forward.py
      check_single_variable_change.py
      compare_shadow_live_reports.py
      create_checkpoint_tag.py
      create_state_db.py
      daily_reject_digest.py
      debug_signal.py
      debug_velocity.py
      generate_feature_activation_report.py
      merge_env_to_config.py
      promotion_gate_report.py
      release_gate_check.py
      render_baseline_commands.py
      run_dry_run_skipmt5.py
      run_dry_run_test.py
      run_validation_pack.py
      suggest_symbol_profiles.py
    typings
      __init__.pyi
      MetaTrader5.pyi
    utils
      __init__.py
      core_utils.py
      logger_setup.py
```

---

## ۷) شاخه‌های خروجی/داده که جدا نگه داشته شده‌اند
- backtest/output = 11558 فایل
- logs = 13 فایل
- runtime = 61 فایل
- data_history = 70 فایل
