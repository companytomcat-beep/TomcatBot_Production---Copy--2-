- ID: TASK-0218
- Title: Audit module prompts against implementation
- Status: done
- Priority: critical
- Dependencies: [TASK-0165, TASK-0217]
- Created At: 2026-03-27 05:36:39
- Updated At: 2026-03-27 06:09:18

## Summary
- Compare the provided module prompt files with the actual module implementations and blueprint execution path to determine whether the modules were implemented correctly.

## Context
- The user believes strategy quality is fundamentally broken and wants to verify module correctness before any rewrite.
- External prompt/taskboard files were provided for the four modules.
- Recent debugging showed many execution bugs in coordination, but this task must answer whether the module implementations themselves drifted from their intended design.

## Scope
- In scope:
- read the four provided prompt/taskboard files
- map each file to the corresponding implementation module
- inspect module engine outputs and how blueprint consumes them
- report mismatches between intended behavior and implemented behavior
- Out of scope:
- rewriting the modules
- rewriting blueprint
- tuning performance thresholds

## Constraints
- No blind conclusions without matching prompt text to actual code.
- No production config changes.

## Assumptions
- The provided prompt files represent the intended design baseline for the current four-module strategy.

## Done Criteria
- [x] Each provided prompt file is reviewed.
- [x] Each corresponding module implementation is inspected.
- [x] A clear judgment is given on whether implementation drift exists.
- [x] Task manager is updated.

## Validation
- Required checks:
- inspect prompt files on Desktop
- inspect corresponding module code under `core/*`
- inspect blueprint consumption path
- Before/after comparison required: no

## Findings
- Module package layout broadly matches the four prompt files; the modules were not built from the wrong idea.
- `ITEE` is close to the prompt in base engines and TES weighting, but `core/itee/mtf.py` adds extra bias states such as `Range_Bullish_Probe`, `Range_Bearish_Probe`, `Bullish_Trend_Probe`, and `Bearish_Trend_Probe` that do not exist in the original prompt.
- `ITEE` is executed with `analysis_window=200` in `core/strategy_blueprint/runtime_bridge.py` while the active project contract still leans on 500-candle module requirements in `config/config.yaml` and unified timeframe prefetch. This is a real contract mismatch.
- `AVANDRA` is close to the prompt in sweep, displacement, delta flip, and premium/discount logic, but there are two meaningful drifts:
- the active `SET-READY` floor is `65`, not the prompt's `70`;
- `core/avandra_v9/poi.py` does not implement the prompt's `Extreme OB` priority exactly. It resolves `OB_FVG`, then `Breaker`, then `OB`, then nearest `FVG`.
- `Ghost SL` is broadly aligned with its 9-gate prompt. No root-level design drift stood out inside the module itself.
- `Wall Hunter` is close to the prompt in liquidity scoring, structure, `OB/FVG`, and sweep logic, but `core/wall_hunter/engine.py` has a real implementation bug: `top_k_liquidity` is effectively a no-op because the pool list is rebuilt without actual truncation.
- The larger drift is outside the modules: `core/strategy_blueprint/contracts.py`, `core/strategy_blueprint/orchestrator.py`, `core/strategy_blueprint/conflict_rules.py`, and `core/strategy_blueprint/runtime_bridge.py` compress rich module outputs into thin stubs and then reinterpret them with extra contracts such as `D1_RANGE`, `WAIT_H4_RANGE`, level repair, extra TP augmentation, and additional veto layers that were not part of the original module prompts.
- Technical judgment: the project is not failing only because the four module ideas are wrong. A large share of the quality loss comes from distortion introduced by the bridge and coordination layer.

## Expected Output / Changed Files
- Files changed:
- `task_manager/done/TASK-0218-audit-module-prompts-against-implementation-2026-03-27_05-36-39.md`
- `task_manager/index.md`
- Files inspected:
- `core/itee/engine.py`
- `core/itee/mtf.py`
- `core/itee/alignment.py`
- `core/avandra_v9/engine.py`
- `core/avandra_v9/trap_engine.py`
- `core/avandra_v9/poi.py`
- `core/sl_finder_ghost/engine.py`
- `core/sl_finder_ghost/protocol.py`
- `core/sl_finder_ghost/bias.py`
- `core/wall_hunter/engine.py`
- `core/wall_hunter/structure.py`
- `core/wall_hunter/liquidity.py`
- `core/wall_hunter/ob_fvg.py`
- `core/wall_hunter/sweeps.py`
- `core/strategy_blueprint/contracts.py`
- `core/strategy_blueprint/orchestrator.py`
- `core/strategy_blueprint/conflict_rules.py`
- `core/strategy_blueprint/runtime_bridge.py`
- `config/config.yaml`

## Risks / Regression Watch
- Possible failure modes:
- prompt files may contain ambiguous or partial requirements
- module names may not map one-to-one without interpretation

## Execution Notes
- Code areas inspected:
- `core/itee/*`
- `core/avandra_v9/*`
- `core/sl_finder_ghost/*`
- `core/wall_hunter/*`
- `core/strategy_blueprint/runtime_bridge.py`
- Important references:
- `C:\\Users\\Administrator\\Desktop\\institutional trap.txt`
- `C:\\Users\\Administrator\\Desktop\\stp finder taskboard.txt`
- `C:\\Users\\Administrator\\Desktop\\task board wall hunter.txt`
- `C:\\Users\\Administrator\\Desktop\\taskboard trend finder.txt`

## Handoff Notes
- If the prompt files are too ambiguous for a firm judgment, the exact ambiguity must be recorded.
- Recommended next step:
- Do not rewrite all four modules first.
- Start redesign from `contracts / orchestrator / runtime_bridge / conflict_rules / state_machine`.
