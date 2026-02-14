"""Minimal end-to-end dry-run pipeline for TomcatBot.

Runs: config -> engine init (NullEngine allowed) -> data fetch -> analytics -> signals -> scoring -> risk -> dry-order execute

This script NEVER sends real MT5 orders.
"""
import os
import argparse
import logging
from datetime import datetime, timezone
import pandas as pd

from core import config_loader
from core.mt5_manager import init_engine
from execution_layer.dry_order_executor import execute_dry_order
from execution_layer import risk_manager
from signal_layers.signal_generator import generate_signals


def load_df_for_symbol(base_dir, symbol, engine, timeframe='H4'):
    try:
        if engine is not None and hasattr(engine, 'fetch_symbol_data'):
            return engine.fetch_symbol_data(symbol, timeframe)
        # fallback: read CSV from data_history
        csv_path = os.path.join(base_dir, 'data_history', f'{symbol}_{timeframe}.csv')
        if os.path.exists(csv_path):
            df = pd.read_csv(csv_path)
            if 'time' in df.columns:
                df['time'] = pd.to_datetime(df['time'])
                df.set_index('time', inplace=True)
            return df
        return pd.DataFrame()
    except Exception:
        logging.exception('Failed to load data for %s', symbol)
        return pd.DataFrame()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-mt5', action='store_true', help='Skip MT5 connect')
    parser.add_argument('--dry-run-orders', dest='dry_run_orders', action='store_true', default=True, help='Execute orders as dry-run (default true)')
    parser.add_argument('--no-dry-run-orders', dest='dry_run_orders', action='store_false', help='Allow real order execution (NOT RECOMMENDED)')
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    log_path = os.path.join(base_dir, 'logs', 'dry_run.log')
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=log_path, format='[%(asctime)s] %(levelname)s: %(message)s')

    # Load config
    cfg = config_loader.config.load() or {}
    symbols = cfg.get('symbols', [])
    if not symbols:
        logging.warning('No symbols configured; exiting')
        print('No symbols found in config; exiting')
        return

    # Init engine (allow NullEngine fallback)
    engine = init_engine(skip_mt5=args.skip_mt5, base_dir=base_dir)

    total_signals = 0
    total_dry_orders = 0
    failures = []
    timeline = []
    executed_keys = set()

    for symbol in symbols:
        try:
            df = load_df_for_symbol(base_dir, symbol, engine, timeframe='H4')
            if df is None or df.empty:
                logging.info('No data for %s; skipping', symbol)
                continue
            sigs = generate_signals(symbol, df)
            total_signals += len(sigs)
            for s in sigs:
                try:
                    dedupe_key = (symbol, str(getattr(s, 'direction', '')).lower())
                    if dedupe_key in executed_keys:
                        continue
                    # compute risk distance
                    if getattr(s, 'sl', None) is None:
                        logging.info('Signal %s has no SL; skipping risk/exec', getattr(s, 'symbol', None))
                        continue
                    risk_distance = abs(float(getattr(s, 'entry_price', getattr(s, 'entry', None))) - float(getattr(s, 'sl')))
                    # read risk percent from config; normalize if config uses decimal (e.g., 0.01)
                    risk_cfg = cfg.get('risk', {}) if isinstance(cfg, dict) else {}
                    rpercent = risk_cfg.get('risk_percent', None)
                    if rpercent is None:
                        rpercent = 1.0
                    try:
                        rfloat = float(rpercent)
                    except Exception:
                        rfloat = 1.0
                    # default mode: percentage (1.0 means 1%). Optional mode:
                    # risk_percent_mode='fraction' to treat 0.01 as 1%.
                    try:
                        mode = str(risk_cfg.get('risk_percent_mode', 'percent')).strip().lower()
                    except Exception:
                        mode = 'percent'
                    if mode == 'fraction':
                        logging.info('Converting fractional risk_percent %s -> %s%%', rfloat, rfloat * 100.0)
                        rfloat = rfloat * 100.0

                    vol = risk_manager.compute_lot_size_top(engine, getattr(s, 'symbol'), risk_distance, rfloat)
                    risk_output = {'volume': vol}

                    if args.dry_run_orders:
                        res = execute_dry_order(s, risk_output, context_score=getattr(s, 'confidence_score', None), db=None, state_mgr=None)
                        total_dry_orders += 1 if res.get('ok') else 0
                        if res.get('ok'):
                            executed_keys.add(dedupe_key)
                        timeline.append({'symbol': symbol, 'signal': getattr(s, 'direction', None), 'sim_id': res.get('sim_id'), 'time': datetime.now(timezone.utc).isoformat()})
                    else:
                        logging.warning('Real order execution requested but disabled by policy; skipping')
                except Exception as e:
                    logging.exception('Failed processing signal for %s: %s', symbol, e)
                    failures.append(str(e))
        except Exception as e:
            logging.exception('Failed processing symbol %s: %s', symbol, e)
            failures.append(str(e))

    # Summary
    print('--- Dry Run Summary ---')
    print('Signals processed:', total_signals)
    print('Dry orders generated:', total_dry_orders)
    print('Module failures:', len(failures))
    for f in failures[:10]:
        print('-', f)
    print('Timeline entries:', len(timeline))
    for t in timeline[:10]:
        print('-', t)


if __name__ == '__main__':
    main()
