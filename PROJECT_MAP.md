# Project map (TomcatBot)

Quick orientation on branch `cursor`. **Production uses blueprint v2 only** (`config/config.yaml` → `strategy_blueprint.engine_version: v2_active`).

## Active runtime

| Path | Role |
|------|------|
| [main.py](main.py) | Live bot entry |
| [core/orchestrator.py](core/orchestrator.py) | Scan + open-trade loops |
| [core/data_engine.py](core/data_engine.py) | MT5 data, ticks, news filter |
| [core/strategy_blueprint/](core/strategy_blueprint/) | Fusion engine, runtime bridge, MTF helpers |
| [core/itee/](core/itee/) | Market bias / regime |
| [core/avandra_v9/](core/avandra_v9/) | Setup / liquidity trap |
| [core/sl_finder_ghost/](core/sl_finder_ghost/) | Dynamic stop |
| [core/wall_hunter/](core/wall_hunter/) | Structure / targets |
| [execution_layer/](execution_layer/) | Orders + [trade_guardian.py](execution_layer/trade_guardian.py) |
| [backtest/run_backtest.py](backtest/run_backtest.py) | Historical simulation |
| [dashboard/](dashboard/) | Web control panel |
| [config/config.yaml](config/config.yaml) | Active settings |
| [config/profiles/](config/profiles/) | Named profiles (see [config/README.md](config/README.md)) |

### Inside `core/strategy_blueprint/`

| Module | Role |
|--------|------|
| `runtime_bridge.py` | Live/backtest entry → v2 |
| `fusion_runtime.py` | Module orchestration + signal emit |
| `fusion.py` / `adapters.py` / `fusion_contracts.py` | Decision fusion |
| `data_bundle.py` | Multi-TF candle bundle |
| `market_structure.py` | Swings / BOS (MTF + guardian) |
| `liquidity_levels.py` / `liquidity_sweep.py` | EQ levels + sweep checks (MTF) |

## Removed (2026-06)

- `core/strategy_blueprint_v2/` — merged into `core/strategy_blueprint/`
- `signal_layers/` — logic moved into blueprint helpers where still needed
- `analytic_layers/` — same

## Archive

| Path | Role |
|------|------|
| [config/archive/](config/archive/) | Old configs and experiment profiles |
| [tools/archive/](tools/archive/) | Retired audit tools |

## Documentation

| Path | Role |
|------|------|
| [documentation/strategy_review/](documentation/strategy_review/) | **Main** strategy docs (Persian) |
| [documentation/strategy_review/03-blueprint-fusion-runtime.md](documentation/strategy_review/03-blueprint-fusion-runtime.md) | Current fusion path |
| [docs/](docs/) | Gates, baselines, operational runbooks |
| [task_manager/index.md](task_manager/index.md) | Task history + open work |

## Local-only (gitignored)

`venv/`, `logs/`, `backtest/output/`, `data_history/`, `runtime/reports/`, `*.db`

## Open tasks

See [task_manager/index.md](task_manager/index.md) — **TASK-0243**, **TASK-0270**, **TASK-0271**.
