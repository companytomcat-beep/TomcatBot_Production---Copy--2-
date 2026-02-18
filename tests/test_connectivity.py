import types
import pytest
from core import mt5_connector


class FakeMT5:
    ACCOUNT_MARGIN_MODE_RETAIL_NETTING = 0
    ACCOUNT_MARGIN_MODE_EXCHANGE = 1
    ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2

    def __init__(self, succeed_on_attempt=3, hedging=True, margin_mode=None, trade_mode=None):
        self.attempts = 0
        self.succeed_on_attempt = succeed_on_attempt
        self.hedging = hedging
        self.margin_mode = margin_mode
        self.trade_mode = trade_mode
        self.last_init_kwargs = None

    def initialize(self, **kwargs):
        self.attempts += 1
        self.last_init_kwargs = dict(kwargs)
        return self.attempts >= self.succeed_on_attempt

    def account_info(self):
        # return a simple object with account mode attributes
        acc = types.SimpleNamespace()
        if self.hedging is not None:
            acc.hedge = self.hedging
        if self.margin_mode is not None:
            acc.margin_mode = self.margin_mode
        if self.trade_mode is not None:
            acc.trade_mode = self.trade_mode
        return acc


def test_safe_connect_retries_and_succeeds():
    fake = FakeMT5(succeed_on_attempt=3, hedging=True)
    sleeps = []

    def fake_sleep(sec):
        sleeps.append(sec)

    # should succeed after 3 attempts and call sleep twice (1s,2s)
    ok = mt5_connector.safe_connect(mt5_module=fake, max_attempts=5, initial_delay=1.0, sleep_func=fake_sleep)
    assert ok is True
    assert fake.attempts == 3
    assert sleeps == [1.0, 2.0]


def test_safe_connect_non_hedging_account_raises():
    fake = FakeMT5(succeed_on_attempt=1, hedging=False)
    with pytest.raises(RuntimeError):
        mt5_connector.safe_connect(mt5_module=fake, max_attempts=1, initial_delay=0.1, sleep_func=lambda s: None)


def test_safe_connect_exhausts_retries_and_raises():
    fake = FakeMT5(succeed_on_attempt=999, hedging=True)
    sleeps = []

    def fake_sleep(sec):
        sleeps.append(sec)

    with pytest.raises(Exception):
        mt5_connector.safe_connect(mt5_module=fake, max_attempts=3, initial_delay=0.5, sleep_func=fake_sleep)
    # sleeps called for attempts 1->2 and 2->3: two sleeps
    assert len(sleeps) == 2


def test_safe_connect_detects_hedging_from_margin_mode():
    fake = FakeMT5(succeed_on_attempt=1, hedging=None, margin_mode=2, trade_mode=0)
    ok = mt5_connector.safe_connect(mt5_module=fake, max_attempts=1, initial_delay=0.1, sleep_func=lambda s: None)
    assert ok is True


def test_safe_connect_trade_mode_numeric_does_not_false_reject():
    fake = FakeMT5(succeed_on_attempt=1, hedging=None, margin_mode=None, trade_mode=0)
    ok = mt5_connector.safe_connect(mt5_module=fake, max_attempts=1, initial_delay=0.1, sleep_func=lambda s: None)
    assert ok is True


def test_safe_connect_passes_credentials_to_initialize():
    fake = FakeMT5(succeed_on_attempt=1, hedging=True)
    ok = mt5_connector.safe_connect(
        mt5_module=fake,
        max_attempts=1,
        initial_delay=0.1,
        sleep_func=lambda s: None,
        login="123456",
        password="pw",
        server="Demo-Server",
    )
    assert ok is True
    assert fake.last_init_kwargs == {"login": 123456, "password": "pw", "server": "Demo-Server"}
