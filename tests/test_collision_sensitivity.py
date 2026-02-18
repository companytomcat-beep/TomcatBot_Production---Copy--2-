from backtest.collision_sensitivity import (
    POLICY_BASELINE,
    POLICY_DISTANCE_OPEN,
    POLICY_OPTIMISTIC,
    POLICY_PESSIMISTIC,
    POLICY_RANDOM_EV,
    compute_collision_sensitivity,
)


def _base_inputs():
    collision_rows = [
        {
            "trade_id": "1",
            "symbol": "EURUSD",
            "candle_timestamp": "2026-01-01T00:00:00+00:00",
            "sl_price": 1.0900,
            "tp_price": 1.1200,
            "collision_detected": True,
        }
    ]
    closed_trades = [
        {
            "ticket": "1",
            "symbol": "EURUSD",
            "side": "BUY",
            "entry_price": 1.1000,
            "initial_sl": 1.0900,
            "initial_tp": 1.1200,
            "net_pnl": -1000.0,
            "close_events": [
                {
                    "price": 1.0900,
                    "volume": 1.0,
                    "pnl": -1000.0,
                    "reason": "sl_and_tp_hit_sl_first",
                }
            ],
            "exit_reason": "sl_and_tp_hit_sl_first",
        }
    ]
    symbol_info = {
        "EURUSD": {
            "tick_size": 0.0001,
            "tick_value": 10.0,
            "point": 0.0001,
        }
    }
    return collision_rows, closed_trades, symbol_info


def _rows_by_policy(rows):
    out = {}
    for r in rows:
        out[str(r.get("policy"))] = r
    return out


def test_collision_sensitivity_policies_emit_expected_exits():
    collision_rows, closed_trades, symbol_info = _base_inputs()
    rows, _summary = compute_collision_sensitivity(
        collision_rows=collision_rows,
        closed_trades=closed_trades,
        symbol_info=symbol_info,
        candle_open_lookup={("EURUSD", "2026-01-01T00:00:00+00:00"): 1.0910},
        total_trades=1,
        total_net_pnl=-1000.0,
    )
    by_policy = _rows_by_policy(rows)
    assert by_policy[POLICY_BASELINE]["assumed_exit"] == "SL"
    assert by_policy[POLICY_PESSIMISTIC]["assumed_exit"] == "SL"
    assert by_policy[POLICY_OPTIMISTIC]["assumed_exit"] == "TP"
    assert by_policy[POLICY_DISTANCE_OPEN]["assumed_exit"] == "SL"
    assert by_policy[POLICY_RANDOM_EV]["assumed_exit"] == "EV_50_50"


def test_collision_sensitivity_random_ev_equals_average_of_sl_tp():
    collision_rows, closed_trades, symbol_info = _base_inputs()
    rows, _summary = compute_collision_sensitivity(
        collision_rows=collision_rows,
        closed_trades=closed_trades,
        symbol_info=symbol_info,
        candle_open_lookup={("EURUSD", "2026-01-01T00:00:00+00:00"): 1.1000},
        total_trades=1,
        total_net_pnl=-1000.0,
    )
    by_policy = _rows_by_policy(rows)
    sl_money = float(by_policy[POLICY_PESSIMISTIC]["pnl_money"])
    tp_money = float(by_policy[POLICY_OPTIMISTIC]["pnl_money"])
    ev_money = float(by_policy[POLICY_RANDOM_EV]["pnl_money"])
    assert abs(ev_money - ((sl_money + tp_money) / 2.0)) < 1e-9


def test_collision_sensitivity_distance_from_open_ambiguous_on_equal_distance():
    collision_rows, closed_trades, symbol_info = _base_inputs()
    rows, _summary = compute_collision_sensitivity(
        collision_rows=collision_rows,
        closed_trades=closed_trades,
        symbol_info=symbol_info,
        candle_open_lookup={("EURUSD", "2026-01-01T00:00:00+00:00"): 1.1050},
        total_trades=1,
        total_net_pnl=-1000.0,
    )
    by_policy = _rows_by_policy(rows)
    dist = by_policy[POLICY_DISTANCE_OPEN]
    sl_money = float(by_policy[POLICY_PESSIMISTIC]["pnl_money"])
    tp_money = float(by_policy[POLICY_OPTIMISTIC]["pnl_money"])
    assert dist["assumed_exit"] == "AMBIGUOUS"
    assert dist["assumed_exit_price"] is None
    assert abs(float(dist["pnl_money"]) - ((sl_money + tp_money) / 2.0)) < 1e-9
