# Wall Hunter Task Board

## EPIC 1 - Foundation
- [x] Create task board and define strict scope (analysis-only module, no trade behavior changes)
- [ ] Scan repo patterns (config, logging, integration, tests)
- [ ] Create `core/wall_hunter/` package skeleton

## EPIC 2 - Contracts and Models
- [ ] Implement typed models in `core/wall_hunter/models.py`
- [ ] Add stable `to_dict()` / `to_json()` serialization
- [ ] Add public exports in `core/wall_hunter/__init__.py`

## EPIC 3 - Indicators
- [ ] Implement ATR14 with `TR` and `HL` modes
- [ ] Implement `SMA(vol,20)`
- [ ] Add deterministic unit tests for indicators

## EPIC 4 - Pivots and Liquidity
- [ ] Implement N=3 pivot detection
- [ ] Implement equal-high/low tie-break (keep latest)
- [ ] Implement ATR-based pivot filter (`range >= 0.5 * ATR`)
- [ ] Implement liquidity levels, touches, age, score
- [ ] Add unit tests for pivots and liquidity scoring

## EPIC 5 - Structure Logic
- [ ] Implement deterministic trend state (`UNKNOWN/UP/DOWN`)
- [ ] Implement BOS/CHoCH (close-only + ATR buffer)
- [ ] Implement institutional confirmation with volume gate
- [ ] Add unit tests for structure logic

## EPIC 6 - OB/FVG Engine
- [ ] Implement Order Block detection and grading constraints
- [ ] Implement displacement validation (3-body sum vs ATR)
- [ ] Implement OB merge, mitigation, invalidation
- [ ] Implement FVG create/partial/mitigated/invalidated lifecycle
- [ ] Implement active FVG merge (`gap < 0.2*ATR`)
- [ ] Add unit tests for OB/FVG lifecycle

## EPIC 7 - Sweep Engine
- [ ] Implement strict sweep/reclaim rules with pip strictness
- [ ] Implement `allow_equal_sweep` toggle behavior
- [ ] Link sweep to best pivot (score then nearest)
- [ ] Add unit tests for sweep behavior

## EPIC 8 - Orchestrator + Telemetry
- [ ] Implement `analyze_4h_context()` in `engine.py`
- [ ] Implement projected path and reaction logic outputs
- [ ] Implement telemetry summary + JSON dump helpers
- [ ] Add deterministic golden fixture test

## EPIC 9 - Feature-Flag Integration (OFF by default)
- [ ] Add `wall_hunter` config model to `core/config_loader.py`
- [ ] Add config defaults to `config/config.yaml`
- [ ] Add safe observer integration helper (`integration.py`)
- [ ] Wire observer hook into live/dry/backtest pipelines
- [ ] Confirm no trading decision changes when disabled

## EPIC 10 - Documentation and Validation
- [ ] Write `docs/wall_hunter_spec.md` (Persian)
- [ ] Run targeted wall_hunter tests
- [ ] Run full test suite
- [ ] Prepare final implementation report
