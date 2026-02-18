from types import SimpleNamespace

from core.scoring_v2 import (
    ScoringV2Breakdown,
    V2_DROP_INSUFFICIENT_MARGIN,
    V2_DROP_LOW_RANK,
    V2_DROP_STICKY_WINNER_ACTIVE,
    V2_DROP_WINDOW_FIXED,
    select_signals_v2,
)


def _mk_signal(symbol: str, final_rank: float, quality: float, confidence: float, setup_level: float):
    return SimpleNamespace(
        symbol=symbol,
        direction="buy",
        setup_type="TEST",
        setup_level=float(setup_level),
        entry_price=float(setup_level),
        scoring_v2=ScoringV2Breakdown(
            quality_score_0_100=float(quality),
            confidence_0_1=float(confidence),
            final_rank_score_0_100=float(final_rank),
            components=[],
            confidence_factors=[],
            reason_codes=["SCORING_V2_COMPUTED"],
        ),
    )


def test_margin_blocks_trade_when_close_scores():
    state = {}
    signals = [
        _mk_signal("EURUSD", final_rank=80.0, quality=80.0, confidence=1.0, setup_level=1.1001),
        _mk_signal("EURUSD", final_rank=77.5, quality=78.0, confidence=1.0, setup_level=1.1002),
    ]
    selected, dropped, _ = select_signals_v2(
        signals,
        cfg={
            "strategy": {
                "scoring_v2_selection_enabled": True,
                "scoring_v2_selection_scope": "PER_SYMBOL",
                "scoring_v2_top_n_per_cycle": 1,
                "scoring_v2_min_rank_margin": 5.0,
            }
        },
        current_bar_index=10,
        state=state,
    )
    assert selected == []
    reasons = [str(d.get("reason_code")) for d in dropped]
    assert V2_DROP_INSUFFICIENT_MARGIN in reasons
    assert V2_DROP_LOW_RANK in reasons


def test_sticky_winner_holds_for_bars():
    state = {}
    cfg = {
        "strategy": {
            "scoring_v2_selection_enabled": True,
            "scoring_v2_selection_scope": "PER_SYMBOL",
            "scoring_v2_top_n_per_cycle": 1,
            "scoring_v2_sticky_winner_enabled": True,
            "scoring_v2_sticky_winner_bars": 3,
            "scoring_v2_min_rank_margin": 10.0,
        }
    }

    cycle1 = [
        _mk_signal("EURUSD", final_rank=80.0, quality=85.0, confidence=0.9, setup_level=1.2001),  # A
        _mk_signal("EURUSD", final_rank=70.0, quality=80.0, confidence=0.88, setup_level=1.2002),  # B
    ]
    sel1, _, _ = select_signals_v2(cycle1, cfg=cfg, current_bar_index=0, state=state)
    assert len(sel1) == 1
    assert float(sel1[0].setup_level) == 1.2001

    cycle2 = [
        _mk_signal("EURUSD", final_rank=80.0, quality=85.0, confidence=0.9, setup_level=1.2001),  # A
        _mk_signal("EURUSD", final_rank=85.0, quality=86.0, confidence=0.9, setup_level=1.2002),  # B slight lead
    ]
    sel2, drop2, _ = select_signals_v2(cycle2, cfg=cfg, current_bar_index=1, state=state)
    assert len(sel2) == 1
    assert float(sel2[0].setup_level) == 1.2001
    assert any(str(d.get("reason_code")) == V2_DROP_STICKY_WINNER_ACTIVE for d in drop2)

    cycle3 = [
        _mk_signal("EURUSD", final_rank=80.0, quality=85.0, confidence=0.9, setup_level=1.2001),  # A
        _mk_signal("EURUSD", final_rank=95.0, quality=90.0, confidence=0.95, setup_level=1.2002),  # B strong lead
    ]
    sel3, _, _ = select_signals_v2(cycle3, cfg=cfg, current_bar_index=2, state=state)
    assert len(sel3) == 1
    assert float(sel3[0].setup_level) == 1.2002


def test_window_fixed_keeps_selection_stable():
    state = {}
    cfg = {
        "strategy": {
            "scoring_v2_selection_enabled": True,
            "scoring_v2_selection_scope": "PER_SYMBOL",
            "scoring_v2_top_n_per_cycle": 1,
            "scoring_v2_window_mode": "FIXED",
            "scoring_v2_window_bars": 2,
            "scoring_v2_max_selected_per_symbol_per_window": 2,
        }
    }

    bar0 = [
        _mk_signal("EURUSD", final_rank=80.0, quality=85.0, confidence=0.9, setup_level=1.3001),  # A
        _mk_signal("EURUSD", final_rank=70.0, quality=80.0, confidence=0.85, setup_level=1.3002),  # B
    ]
    sel0, _, _ = select_signals_v2(bar0, cfg=cfg, current_bar_index=0, state=state)
    assert len(sel0) == 1
    assert float(sel0[0].setup_level) == 1.3001

    bar1 = [
        _mk_signal("EURUSD", final_rank=60.0, quality=70.0, confidence=0.8, setup_level=1.3001),  # A weak
        _mk_signal("EURUSD", final_rank=90.0, quality=92.0, confidence=0.95, setup_level=1.3002),  # B strong
    ]
    sel1, drop1, _ = select_signals_v2(bar1, cfg=cfg, current_bar_index=1, state=state)
    assert len(sel1) == 1
    assert float(sel1[0].setup_level) == 1.3001
    assert any(str(d.get("reason_code")) == V2_DROP_WINDOW_FIXED for d in drop1)

    bar2 = [
        _mk_signal("EURUSD", final_rank=60.0, quality=70.0, confidence=0.8, setup_level=1.3001),  # A weak
        _mk_signal("EURUSD", final_rank=90.0, quality=92.0, confidence=0.95, setup_level=1.3002),  # B strong
    ]
    sel2, _, _ = select_signals_v2(bar2, cfg=cfg, current_bar_index=2, state=state)
    assert len(sel2) == 1
    assert float(sel2[0].setup_level) == 1.3002


def test_defaults_do_not_change_behavior():
    signals = [
        _mk_signal("EURUSD", final_rank=45.0, quality=60.0, confidence=0.75, setup_level=1.4001),
        _mk_signal("EURUSD", final_rank=80.0, quality=85.0, confidence=0.94, setup_level=1.4002),
    ]
    cfg = {
        "strategy": {
            "scoring_v2_selection_enabled": False,
            "scoring_v2_window_mode": "FIXED",
            "scoring_v2_window_bars": 3,
            "scoring_v2_sticky_winner_enabled": True,
            "scoring_v2_sticky_winner_bars": 4,
            "scoring_v2_min_rank_margin": 10.0,
        }
    }
    selected, dropped, summary = select_signals_v2(signals, cfg=cfg, current_bar_index=5, state={})
    assert summary.get("enabled") is False
    assert selected == signals
    assert dropped == []
