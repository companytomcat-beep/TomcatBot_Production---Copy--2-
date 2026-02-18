import types

from core import data_engine as de


class _FakeMT5:
    TIMEFRAME_H4 = 1

    def __init__(self):
        self.copy_calls = 0
        self.selected = False

    def initialize(self, **kwargs):
        return True

    def account_info(self):
        return types.SimpleNamespace(login=123456)

    def copy_rates_from_pos(self, symbol, tf_const, start, count):
        self.copy_calls += 1
        if self.copy_calls == 1:
            return None
        return [
            {
                "time": 1700000000,
                "open": 1.0,
                "high": 1.1,
                "low": 0.9,
                "close": 1.05,
                "tick_volume": 10,
            }
        ]

    def symbol_select(self, symbol, enabled):
        self.selected = True
        return True

    def last_error(self):
        return (1, "Success")


def test_fetch_symbol_data_retries_after_symbol_select(monkeypatch):
    fake = _FakeMT5()
    monkeypatch.setattr(de, "mt5", fake)

    engine = de.MetaTraderEngine(connect_on_init=False)
    engine.connected = True

    df = engine.fetch_symbol_data("EURUSD", "H4", count=1)
    assert not df.empty
    assert fake.selected is True
    assert fake.copy_calls >= 2
