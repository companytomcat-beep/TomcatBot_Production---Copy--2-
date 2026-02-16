import threading

import main as main_mod


def _reset_active_trade_state():
    with main_mod._active_trades_guard("test_reset"):
        main_mod.active_trades[:] = []
    main_mod._active_trades_stats["duplicate_ticket_prevented"] = 0
    main_mod._active_trades_stats["duplicate_side_prevented"] = 0
    main_mod._active_trades_stats["lock_contention_waits"] = 0
    main_mod._active_trades_stats["missing_trade_update_skips"] = 0


def test_concurrent_append_prevents_duplicate_ticket():
    _reset_active_trade_state()
    trade = {
        "symbol": "EURUSD",
        "type": "BUY",
        "entry": 1.1,
        "sl": 1.0,
        "tp": 1.2,
        "position_ticket": "T-12345",
        "volume": 0.1,
        "partial_taken": False,
        "timestamp": "2026-01-01T00:00:00+00:00",
    }

    def _worker():
        for _ in range(50):
            main_mod._append_active_trade_if_absent(trade)

    threads = [threading.Thread(target=_worker) for _ in range(12)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    snapshot = main_mod._active_trades_snapshot()
    assert len(snapshot) == 1
    assert str(snapshot[0].get("position_ticket")) == "T-12345"
    assert int(main_mod._active_trades_stats.get("duplicate_ticket_prevented", 0)) > 0
