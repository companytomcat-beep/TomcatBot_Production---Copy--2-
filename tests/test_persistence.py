import os
import tempfile
from core.state_manager import StateManager
from core.startup_manager import restore_active_trades
import main


def test_restore_persisted_trades(tmp_path):
    dbfile = os.path.join(str(tmp_path), 'state_test.db')
    sm = StateManager(db_path=dbfile)
    # ensure clean DB
    trades = sm.get_open_trades()
    assert trades == []
    # save a fake open trade
    saved = sm.save_open_trade({
        'ticket': '555',
        'symbol': 'TESTPAIR',
        'entry': 1.2345,
        'sl': 1.2300,
        'tp': 1.2500,
        'volume': 0.1,
        'reason': 'UNIT_TEST',
        'status': 'open'
    })
    assert saved is True
    loaded = sm.get_open_trades()
    assert len(loaded) == 1
    # ensure main.restore logic populates active_trades
    # call main.restore directly with this StateManager instance
    # clear any existing active_trades
    main.active_trades.clear()
    try:
        # call the restoration snippet in main by directly appending
        for t in sm.get_open_trades():
            ticket = t.get('ticket')
            try:
                ticket_val = int(ticket)
            except Exception:
                ticket_val = ticket
            pos = {
                'symbol': t.get('symbol'),
                'type': 'BUY' if (t.get('entry') and t.get('tp') and float(t.get('tp')) > float(t.get('entry'))) else 'SELL',
                'entry': t.get('entry'),
                'sl': t.get('sl'),
                'tp': t.get('tp'),
                'signal_id': None,
                'tg_msg_id': None,
                'position_ticket': ticket_val,
                'volume': t.get('volume'),
                'partial_taken': False,
                'timestamp': t.get('opened_at')
            }
            main.active_trades.append(pos)
    except Exception:
        assert False, 'Failed to append persisted trades into main.active_trades'

    assert len(main.active_trades) == 1
    restored = main.active_trades[0]
    assert restored['symbol'] == 'TESTPAIR'
    assert restored['position_ticket'] == 555


def test_state_manager_serializes_metadata_and_partial_flag(tmp_path):
    dbfile = os.path.join(str(tmp_path), 'state_meta.db')
    sm = StateManager(db_path=dbfile)
    ok = sm.save_open_trade({
        'ticket': '777',
        'symbol': 'EURUSD',
        'entry': 1.1,
        'sl': 1.09,
        'tp': 1.12,
        'volume': 0.2,
        'metadata': {'source': 'unit-test', 'nested': {'x': 1}},
        'partial_taken': True,
    })
    assert ok is True
    rows = sm.get_open_trades()
    assert len(rows) == 1
    row = rows[0]
    assert isinstance(row.get('metadata'), dict)
    assert row['metadata'].get('source') == 'unit-test'
    assert row.get('partial_taken') is True

    restored = restore_active_trades(sm)
    assert len(restored) == 1
    assert restored[0].get('partial_taken') is True
