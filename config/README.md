# Config

## Active

- `config.yaml` — production default (`strategy_blueprint.engine_version: v2_active`)
- `profiles/` — only profiles used by tools or current calibration (see list below)

### Active profiles

| File | Use |
|------|-----|
| `usdjpy_single_symbol_calibration.yaml` | USDJPY isolated calibration / backtests |
| `war_window_pack.yaml` | Fixed war-window baseline commands |
| `baseline_pack.yaml` | `tools/render_baseline_commands.py` default |
| `blueprint_v2_active_*` | v2 smoke / fast backtests |
| `release_gate.yaml` / `oos_gate.yaml` | Gate checkers |
| `demo_balanced.yaml` | Demo run profile |
| `dashboard_alert_rules.yaml` | Dashboard alerts |
| `symbol_profiles_suggested.yaml` / `symbol_profile_template.yaml` | Symbol profile workflow |
| `blueprint_tune_control.yaml` | `tools/run_validation_pack.py` baseline |

## Archive

Old snapshots and experiment profiles live under `archive/` (not loaded unless you pass `--config-path` explicitly).
