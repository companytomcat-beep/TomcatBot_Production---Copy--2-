# Project map (TomcatBot)



Quick orientation on branch `cursor`. **Production uses blueprint v2 only** (`config/config.yaml` → `strategy_blueprint.engine_version: v2_active`).



## Active runtime



| Path | Role |

|------|------|

| [main.py](main.py) | Live bootstrap |

| [live/scan_pipeline.py](live/scan_pipeline.py) | Scan cycle + execution gates |

| [live/trade_lifecycle.py](live/trade_lifecycle.py) | Open-trade management loop |

| [core/orchestrator.py](core/orchestrator.py) | Schedules scan + trade loops |

| [core/data_engine.py](core/data_engine.py) | MT5 data, ticks, news filter |

| [core/strategy_blueprint/](core/strategy_blueprint/) | Fusion engine, runtime bridge, MTF helpers |

| [core/itee/](core/itee/) | Market bias / regime |

| [core/avandra_v9/](core/avandra_v9/) | Setup / liquidity trap |

| [core/sl_finder_ghost/](core/sl_finder_ghost/) | Dynamic stop |

| [core/wall_hunter/](core/wall_hunter/) | Structure / targets |

| [execution_layer/](execution_layer/) | Orders + [trade_guardian.py](execution_layer/trade_guardian.py) |

| [backtest/run_backtest.py](backtest/run_backtest.py) | Backtest CLI + orchestration |

| [backtest/engine/](backtest/engine/) | Broker, loader, bar loop, reporting |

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



## Documentation (single tree)



| Path | Role |

|------|------|

| [documentation/README.md](documentation/README.md) | **Index** — start here |

| [documentation/strategy/](documentation/strategy/) | Persian strategy walkthrough (active path) |

| [documentation/strategy/03-blueprint-fusion-runtime.md](documentation/strategy/03-blueprint-fusion-runtime.md) | Fusion runtime |

| [documentation/operations/](documentation/operations/) | Gates, runbooks, baselines, protocols |

| [documentation/modules/](documentation/modules/) | Module specs |

| [documentation/project/](documentation/project/) | Feature catalog, cleanup inventory, bugs |

| [documentation/archive/](documentation/archive/) | Historical docs |



## Archive / removed from runtime



| Path | Role |

|------|------|

| [config/archive/](config/archive/) | Old configs and experiment profiles |

| [tools/archive/](tools/archive/) | Retired audit tools |



## Local-only (gitignored)



`venv/`, `logs/`, `backtest/output/`, `data_history/`, `runtime/`, `*.db`



## Open tasks



See [task_manager/index.md](task_manager/index.md) — **TASK-0243**, **TASK-0270**, **TASK-0271**.

