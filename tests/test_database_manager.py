import threading

from core.database_manager import DatabaseManager


def test_close_does_not_deadlock():
    db = DatabaseManager(':memory:')

    t = threading.Thread(target=db.close, daemon=True)
    t.start()
    t.join(timeout=2.0)

    assert not t.is_alive(), 'DatabaseManager.close() deadlocked'
