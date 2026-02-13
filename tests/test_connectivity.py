import types
import pytest
from core import mt5_connector


class FakeMT5:
    def __init__(self, succeed_on_attempt=3, hedging=True):
        self.attempts = 0
        self.succeed_on_attempt = succeed_on_attempt
        self.hedging = hedging

    def initialize(self):
        self.attempts += 1
        return self.attempts >= self.succeed_on_attempt

    def account_info(self):
        # return a simple object with attribute 'hedge'
        acc = types.SimpleNamespace()
        acc.hedge = self.hedging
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