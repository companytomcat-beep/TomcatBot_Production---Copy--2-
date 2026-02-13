#!/usr/bin/env python3
"""Simple dry-run integration test without Unicode console output issues."""

import os
import sys
import logging
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)


def test_imports() -> bool:
    print('\n[TEST] Checking imports...')
    try:
        from core import config_loader  # noqa: F401
        logger.info('PASS: config_loader imported')
    except Exception as exc:
        logger.error('FAIL: config_loader import failed: %s', exc)
        return False

    try:
        from execution_layer.dry_order_executor import execute_dry_order  # noqa: F401
        logger.info('PASS: execute_dry_order imported')
    except Exception as exc:
        logger.error('FAIL: execute_dry_order import failed: %s', exc)
        return False

    try:
        from execution_layer import risk_manager  # noqa: F401
        logger.info('PASS: risk_manager imported')
    except Exception as exc:
        logger.error('FAIL: risk_manager import failed: %s', exc)
        return False

    try:
        from signal_layers.signal_generator import generate_signals  # noqa: F401
        logger.info('PASS: signal_generator imported')
    except Exception as exc:
        logger.error('FAIL: signal_generator import failed: %s', exc)
        return False

    try:
        from utils import NullEngine, NullDatabase  # noqa: F401
        logger.info('PASS: utils imported')
    except Exception as exc:
        logger.error('FAIL: utils import failed: %s', exc)
        return False

    return True


def test_config_load() -> bool:
    print('\n[TEST] Loading config...')
    try:
        from core import config_loader
        cfg = config_loader.config.load()
        if not cfg:
            logger.warning('FAIL: config loaded but empty')
            return False
        symbols = cfg.get('symbols', [])
        logger.info('PASS: config loaded with %d symbols', len(symbols))
        return True
    except Exception as exc:
        logger.error('FAIL: config load failed: %s', exc)
        return False


def test_null_engine() -> bool:
    print('\n[TEST] Testing NullEngine safety...')
    try:
        from utils import NullEngine
        engine = NullEngine()
        _ = engine.get_account_balance()
        _ = engine.get_symbol_info('EURUSD')
        _ = engine.get_cached('EURUSD', 'H4')
        logger.info('PASS: NullEngine methods executed safely')
        return True
    except Exception as exc:
        logger.exception('FAIL: NullEngine test failed: %s', exc)
        return False


def test_dry_order_execution() -> bool:
    print('\n[TEST] Testing dry-order execution...')
    try:
        from execution_layer.dry_order_executor import execute_dry_order

        @dataclass
        class FakeSignal:
            symbol: str = 'EURUSD'
            direction: str = 'buy'
            entry_price: float = 1.0950
            sl: float = 1.0900
            tp: float = 1.1050
            confidence_score: float = 85.0

        sig = FakeSignal()
        risk_output = {'volume': 0.1}
        result = execute_dry_order(sig, risk_output, context_score=85.0, db=None, state_mgr=None)
        if result.get('ok'):
            logger.info('PASS: dry-order execution succeeded: %s', result.get('sim_id'))
            return True
        logger.error('FAIL: dry-order execution failed: %s', result.get('error'))
        return False
    except Exception as exc:
        logger.exception('FAIL: dry-order test raised exception: %s', exc)
        return False


def main() -> int:
    print('=' * 60)
    print('TomcatBot Dry-Run Module Integration Test')
    print('=' * 60)

    results = {
        'imports': test_imports(),
        'config': test_config_load(),
        'null_engine': test_null_engine(),
        'dry_order': test_dry_order_execution(),
    }

    print('\n' + '=' * 60)
    print('Test Summary:')
    print('=' * 60)
    for test_name, passed in results.items():
        status = 'PASS' if passed else 'FAIL'
        print(f'  {test_name:20s} {status}')

    all_passed = all(results.values())
    if all_passed:
        print('\nPASS: All integration checks passed.')
        return 0
    print('\nFAIL: One or more integration checks failed.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
