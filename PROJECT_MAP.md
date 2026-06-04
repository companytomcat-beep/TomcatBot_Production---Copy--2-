# Project map (TomcatBot)

Quick orientation after cleanup on branch `cursor`. **Production path uses blueprint v1** (`config/config.yaml` → `strategy_blueprint.engine_version: v1`).

## Active runtime

| Path | Role |
|------|------|
| [main.py](main.py) | Live bot entry |
| [core/orchestrator.py](core/orchestrator.py) | Scan + open-trade loops |
| [core/data_engine.py](core/data_engine.py) | MT5 data, ticks, news filter |
| [core/strategy_blueprint/](core/strategy_blueprint/) | **Active** fusion (v1) |
| [core/itee/](core/itee/) | Market bias / regime |
| [core/avandra_v9/](core/avandra_v9/) | Setup / liquidity trap |
| [core/sl_finder_ghost/](core/sl_finder_ghost/) | Dynamic stop |
| [core/wall_hunter/](core/wall_hunter/) | Structure / targets |
| [execution_layer/](execution_layer/) | Orders + [trade_guardian.py](execution_layer/trade_guardian.py) |
| [backtest/run_backtest.py](backtest/run_backtest.py) | Historical simulation |
| [dashboard/](dashboard/) | Web control panel |
| [config/config.yaml](config/config.yaml) | Active settings |
| [config/profiles/](config/profiles/) | Named profiles (see [config/README.md](config/README.md)) |

## Shared helpers (still imported)

| Path | Role |
|------|------|
| [signal_layers/](signal_layers/) | Sweep / entry helpers (used by mtf_utils) |
| [analytic_layers/](analytic_layers/) | Swings, liquidity, FVG (used by guardian + mtf) |

## Experimental / non-production

| Path | Role |
|------|------|
| [core/strategy_blueprint_v2/](core/strategy_blueprint_v2/) | v2 engine (profiles only; not default) |
| [config/archive/](config/archive/) | Old configs and tuning YAML |
| [signal_layers/](signal_layers/) + [analytic_layers/](analytic_layers/) | Legacy layers — do not delete without refactor |

## Documentation

| Path | Role |
|------|------|
| [documentation/strategy_review/](documentation/strategy_review/) | **Main** strategy docs (Persian) |
| [documentation/README.md](documentation/README.md) | Doc index |
| [docs/](docs/) | Gates, baselines, operational runbooks |
| [task_manager/index.md](task_manager/index.md) | Task history + open work |

## Local-only (gitignored)

`venv/`, `logs/`, `backtest/output/`, `data_history/`, `runtime/reports/`, `*.db`

## Open tasks

See [task_manager/index.md](task_manager/index.md) — **TASK-0243**, **TASK-0270**, **TASK-0271**.
