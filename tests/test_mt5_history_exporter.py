from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from core.mt5_history_exporter import (
    DEFAULT_DEAL_FIELDS,
    DEFAULT_ORDER_FIELDS,
    MT5HistoryExporter,
)


class DummyHistoryEngine:
    def __init__(self, *, deals=None, orders=None, positions=None):
        self._deals = list(deals or [])
        self._orders = list(orders or [])
        self._positions = list(positions or [])

    def get_history_deals(self, date_from=None, date_to=None):
        _ = date_from, date_to
        return list(self._deals)

    def get_history_orders(self, date_from=None, date_to=None):
        _ = date_from, date_to
        return list(self._orders)

    def get_open_positions_full(self):
        return list(self._positions)


def test_history_exporter_writes_all_default_headers_when_history_empty(tmp_path: Path):
    exporter = MT5HistoryExporter(
        DummyHistoryEngine(),
        output_dir=str(tmp_path),
        interval_sec=60,
    )

    summary = exporter.sync_once()

    deals = pd.read_csv(summary["deals_csv"], dtype=object, keep_default_na=False)
    orders = pd.read_csv(summary["orders_csv"], dtype=object, keep_default_na=False)

    assert deals.empty
    assert orders.empty
    assert list(deals.columns) == DEFAULT_DEAL_FIELDS
    assert list(orders.columns) == DEFAULT_ORDER_FIELDS


def test_history_exporter_merges_rows_and_preserves_extra_mt5_columns(tmp_path: Path):
    engine_first = DummyHistoryEngine(
        deals=[
            {
                "ticket": 101,
                "time_msc": 1000,
                "symbol": "EURUSD",
                "profit": 12.5,
                "external_id": "deal-a",
            }
        ],
        orders=[
            {
                "ticket": 201,
                "time_done_msc": 2000,
                "symbol": "EURUSD",
                "price_open": 1.1,
                "external_id": "ord-a",
            }
        ],
        positions=[
            {"ticket": 301, "symbol": "EURUSD", "volume": 0.1, "comment": "live"},
        ],
    )
    exporter = MT5HistoryExporter(
        engine_first,
        output_dir=str(tmp_path),
        interval_sec=60,
    )
    exporter.sync_once()

    engine_second = DummyHistoryEngine(
        deals=[
            {
                "ticket": 101,
                "time_msc": 1000,
                "symbol": "EURUSD",
                "profit": 13.0,
                "external_id": "deal-a-updated",
                "fee": -0.5,
            },
            {
                "ticket": 102,
                "time_msc": 1200,
                "symbol": "BTCUSD",
                "profit": 5.0,
                "custom_broker_field": "x",
            },
        ],
        orders=[
            {
                "ticket": 201,
                "time_done_msc": 2000,
                "symbol": "EURUSD",
                "price_open": 1.2,
            },
            {
                "ticket": 202,
                "time_done_msc": 2500,
                "symbol": "BTCUSD",
                "price_open": 85000,
                "price_stoplimit": 0,
            },
        ],
        positions=[
            {"ticket": 302, "symbol": "BTCUSD", "volume": 0.01, "comment": "runner"},
        ],
    )
    exporter.engine = engine_second
    exporter.sync_once()

    deals = pd.read_csv(exporter.deals_csv_path, dtype=object, keep_default_na=False)
    orders = pd.read_csv(exporter.orders_csv_path, dtype=object, keep_default_na=False)
    positions = pd.read_csv(exporter.positions_csv_path, dtype=object, keep_default_na=False)
    state = json.loads(exporter.state_path.read_text(encoding="utf-8"))

    assert set(DEFAULT_DEAL_FIELDS).issubset(set(deals.columns))
    assert "custom_broker_field" in deals.columns
    assert len(deals) == 2
    assert deals.loc[deals["ticket"] == "101", "external_id"].iloc[0] == "deal-a-updated"

    assert set(DEFAULT_ORDER_FIELDS).issubset(set(orders.columns))
    assert len(orders) == 2
    assert orders.loc[orders["ticket"] == "201", "price_open"].iloc[0] == "1.2"

    assert len(positions) == 1
    assert positions.loc[0, "ticket"] == "302"
    assert int(state["last_deal_time_msc"]) == 1200
    assert int(state["last_order_time_msc"]) == 2500
