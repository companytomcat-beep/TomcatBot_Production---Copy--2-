import io
import logging

from core.colored_logger import (
    ANSI_GREEN,
    ANSI_RED,
    PlainFormatter,
    SignalConsoleFormatter,
    emit_signal_event,
    format_buy,
    format_sell,
)


def test_format_buy_sell_wrap_with_ansi_codes() -> None:
    buy = format_buy("BUY message")
    sell = format_sell("SELL message")
    assert ANSI_GREEN in buy
    assert ANSI_RED in sell
    assert buy.endswith("\x1b[0m")
    assert sell.endswith("\x1b[0m")


def test_plain_formatter_strips_ansi_codes_for_file_output() -> None:
    rec = logging.LogRecord(
        name="t",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=format_buy("colored"),
        args=(),
        exc_info=None,
    )
    fmt = PlainFormatter("%(message)s")
    out = fmt.format(rec)
    assert "\x1b[" not in out
    assert out == "colored"


def test_emit_signal_event_with_console_formatter_in_backtest_like_logger() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(SignalConsoleFormatter("%(message)s"))

    logger = logging.getLogger("test_signal_console_logger")
    logger.handlers = []
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    logger.addHandler(handler)

    emit_signal_event(
        logger,
        level=logging.INFO,
        event="SIGNAL_DETECTED",
        symbol="EURUSD",
        direction="BUY",
        message="event=SIGNAL_DETECTED | symbol=EURUSD",
    )

    text = stream.getvalue()
    assert "SIGNAL_DETECTED" in text
    assert "\x1b[" in text
