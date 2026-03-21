from pathlib import Path
import shutil

import pandas as pd

from tools.time_mgmt_burst_audit import (
    _load_management,
    _load_raw_timeframe,
    _load_trades,
    render_md,
)


def _write_csv(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_burst_audit_explains_out_of_band_protection_case() -> None:
    root_tmp = Path("tests") / "_tmp_time_mgmt_burst_audit_tool"
    if root_tmp.exists():
        shutil.rmtree(root_tmp, ignore_errors=True)
    run_dir = root_tmp / "run"
    try:
        raw_dir = run_dir / "raw_data"
        raw_dir.mkdir(parents=True)

        ts = pd.date_range("2026-02-09T00:00:00Z", periods=17, freq="15min", tz="UTC")
        raw_rows = []
        closes = [
            100.0,
            100.2,
            100.1,
            99.9,
            99.8,
            99.7,
            99.6,
            99.5,
            99.4,
            99.3,
            99.2,
            99.1,
            99.0,
            99.25,
            99.2,
            99.1,
            99.0,
        ]
        for t, close in zip(ts, closes):
            raw_rows.append(
                {
                    "time": t.isoformat(),
                    "open": close,
                    "high": close + 0.05,
                    "low": close - 0.05,
                    "close": close,
                }
            )
        _write_csv(raw_dir / "TEST_M15.csv", raw_rows)

        _write_csv(
            run_dir / "backtest_trades.csv",
            [
                {
                    "ticket": "14",
                    "symbol": "TEST",
                    "side": "BUY",
                    "entry_time": ts[1].isoformat(),
                    "exit_time": ts[15].isoformat(),
                    "duration_bars": 15,
                    "entry_price": 100.0,
                    "initial_sl": 90.385,
                },
                {
                    "ticket": "15",
                    "symbol": "TEST",
                    "side": "BUY",
                    "entry_time": ts[8].isoformat(),
                    "exit_time": ts[16].isoformat(),
                    "duration_bars": 16,
                    "entry_price": 100.0,
                    "initial_sl": 99.0,
                },
            ],
        )
        _write_csv(
            run_dir / "management_events.csv",
            [
                {
                    "time": ts[13].isoformat(),
                    "ticket": "14",
                    "event_type": "TIME_MGMT_PROTECT_UPDATE",
                    "reason_code": "",
                }
            ],
        )

        report = render_md(
            _load_trades(run_dir),
            _load_management(run_dir),
            _load_raw_timeframe(run_dir, "TEST", "M15"),
            symbol="TEST",
            timeframe="M15",
            start=pd.Timestamp(ts[8]),
            end=pd.Timestamp(ts[8]),
            grace_bars=12,
            protection_bars=24,
            hard_bars=48,
            min_progress_r=0.2,
            compare_tickets=["14"],
        )

        assert "Ticket 15 was the only burst trade to leave grace without a protect update" in report
        assert "Entered protection on 2026-02-09T03:15:00+00:00 with progress -0.750R" in report
        assert "outside the +/-0.200R tighten band" in report
        assert "Protection updated on 2026-02-09T03:15:00+00:00" in report
    finally:
        shutil.rmtree(root_tmp, ignore_errors=True)
