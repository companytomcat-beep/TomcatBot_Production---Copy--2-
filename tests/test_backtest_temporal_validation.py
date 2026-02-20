import pandas as pd

from backtest.run_backtest import _compute_temporal_validation


def test_temporal_validation_outputs_oos_and_walk_forward_sections():
    trades = pd.DataFrame(
        [
            {"exit_time": "2026-01-01T00:00:00Z", "net_pnl": 10.0},
            {"exit_time": "2026-01-05T00:00:00Z", "net_pnl": -5.0},
            {"exit_time": "2026-01-10T00:00:00Z", "net_pnl": 8.0},
            {"exit_time": "2026-01-15T00:00:00Z", "net_pnl": -2.0},
            {"exit_time": "2026-01-20T00:00:00Z", "net_pnl": 4.0},
            {"exit_time": "2026-01-25T00:00:00Z", "net_pnl": 6.0},
        ]
    )
    temporal = _compute_temporal_validation(trades_df=trades, oos_ratio=0.3, walk_forward_folds=3)

    assert temporal["oos"]["enabled"] is True
    assert temporal["oos"]["split_time_utc"] is not None
    assert temporal["oos"]["out_of_sample"]["total_trades"] > 0

    assert temporal["walk_forward"]["enabled"] is True
    assert len(temporal["walk_forward"]["folds"]) == 3
    assert temporal["walk_forward"]["summary"]["fold_count"] == 3

