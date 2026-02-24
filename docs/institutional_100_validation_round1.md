# Institutional 100 Validation - Round 1

- Generated at: `2026-02-24T11:53:16.224938+00:00`
- Total IDs: `25`
- Passed: `25`
- Failed: `0`

## PASS/FAIL by Task ID

- `I100-A001`: `PASS`
  - exists=True docs/feature_activation_report.md
- `I100-A002`: `PASS`
  - switches=time_filter_enabled,volume_confirmation_scoring_enabled,displacement_scoring_enabled,divergence_scoring_enabled,inducement_scoring_enabled,fvg_confluence_enabled,context_scoring_enabled,sweep_freshness_enforced in core/config_loader.py
- `I100-A003`: `PASS`
  - safe defaults=true for new switches in core/config_loader.py
- `I100-A004`: `PASS`
  - tool_exists=True
  - report_exists=True
- `I100-A005`: `PASS`
  - smoke_ok=True
  - config_path_meta_ok=True
  - smoke_metrics={"strict": {"run_id": "VALID_STRICT_20260224_115254", "run_dir": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_STRICT_20260224_115254", "report_path": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_STRICT_20260224_115254\\backtest_report.json", "trades": 0, "net_profit": 0.0, "profit_factor": null, "config_path_meta": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_strict.yaml"}, "balanced": {"run_id": "VALID_BALANCED_20260224_115254", "run_dir": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_BALANCED_20260224_115254", "report_path": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_BALANCED_20260224_115254\\backtest_report.json", "trades": 2, "net_profit": -0.13000000000018547, "profit_factor": 0.7291666666663005, "config_path_meta": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_balanced.yaml"}, "aggressive": {"run_id": "VALID_AGGRESSIVE_20260224_115254", "run_dir": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_AGGRESSIVE_20260224_115254", "report_path": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_AGGRESSIVE_20260224_115254\\backtest_report.json", "trades": 1, "net_profit": 0.3349999999999742, "profit_factor": null, "config_path_meta": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_aggressive.yaml"}}
- `I100-B001`: `PASS`
  - docs/feature_catalog_detailed.md has workflow section
- `I100-B002`: `PASS`
  - signal_layers/signal_generator.py SELL path + tests/test_sell_signal_generation.py
- `I100-B003`: `PASS`
  - MTF causal/incremental tests exist
- `I100-B004`: `PASS`
  - post-fill anchoring verification tests exist
- `I100-B005`: `PASS`
  - backtest realism/collision tests exist
- `I100-C001`: `PASS`
  - feature activation report exists
- `I100-C002`: `PASS`
  - activation report generator exists
- `I100-C003`: `PASS`
  - profile_files={"strict": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_strict.yaml", "balanced": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_balanced.yaml", "aggressive": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_aggressive.yaml"}
- `I100-C004`: `PASS`
  - docs/institutional_profile_migration.md exists
- `I100-D001`: `PASS`
  - feature catalog exists (switch feasibility documented)
- `I100-D002`: `PASS`
  - time_filter_enabled in config_loader
- `I100-D003`: `PASS`
  - volume/displacement/divergence scoring switches in config_loader
- `I100-D004`: `PASS`
  - inducement/fvg/context switches in config_loader
- `I100-D005`: `PASS`
  - sweep_freshness_enforced in config_loader
- `I100-D006`: `PASS`
  - signal diagnostics expose new switch states
- `I100-E001`: `PASS`
  - local-score soft-pass gated by context_scoring_enabled switch
- `I100-E002`: `PASS`
  - sweep freshness gating is switchable
- `I100-E003`: `PASS`
  - context scoring decoupled by explicit switch
- `I100-E004`: `PASS`
  - backtest accepts config-path for systematic tuning runs
- `I100-E005`: `PASS`
  - layered regression checklist exists

## Smoke Metrics (Profiles)

- `strict`: `{"run_id": "VALID_STRICT_20260224_115254", "run_dir": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_STRICT_20260224_115254", "report_path": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_STRICT_20260224_115254\\backtest_report.json", "trades": 0, "net_profit": 0.0, "profit_factor": null, "config_path_meta": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_strict.yaml"}`
- `balanced`: `{"run_id": "VALID_BALANCED_20260224_115254", "run_dir": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_BALANCED_20260224_115254", "report_path": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_BALANCED_20260224_115254\\backtest_report.json", "trades": 2, "net_profit": -0.13000000000018547, "profit_factor": 0.7291666666663005, "config_path_meta": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_balanced.yaml"}`
- `aggressive`: `{"run_id": "VALID_AGGRESSIVE_20260224_115254", "run_dir": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_AGGRESSIVE_20260224_115254", "report_path": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\backtest\\output\\VALID_AGGRESSIVE_20260224_115254\\backtest_report.json", "trades": 1, "net_profit": 0.3349999999999742, "profit_factor": null, "config_path_meta": "C:\\Users\\Administrator\\Desktop\\vs code projects\\TomcatBot_Production - Copy (2)\\config\\profiles\\institutional\\institutional_aggressive.yaml"}`
