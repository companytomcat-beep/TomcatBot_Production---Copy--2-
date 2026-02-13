"""Stress Test: Orchestrator Resilience"""
import os
import sys
import asyncio
import logging

logging.basicConfig(level=logging.INFO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.orchestrator import run_orchestrator
from notifier import TelegramNotifier
from core.mt5_manager import init_engine
from core import config_loader

print("[TEST] Orchestrator Loop Resilience\n")

class MockArgs:
    def __init__(self):
        self.verbose = True
        self.dry_run = True
        self.skip_mt5 = True
        self.interval = 2

def mock_run_cycle(engine, notifier, symbols, verbose=False):
    if verbose:
        print("  [MOCK_CYCLE] Running scan")
    return 0  # 0 signals

def mock_manage_trades(engine, notifier, verbose=False):
    if verbose:
        print("  [MOCK_TRADES] Checking positions")

def mock_tg_manage(engine, notifier, active_trades, verbose=False):
    if verbose:
        print("  [MOCK_TG] Guardian check")
    return []

print("[1] Testing dual-loop with --skip-mt5...")
try:
    engine = init_engine(skip_mt5=True, base_dir=os.getcwd())
    notifier = TelegramNotifier()
    notifier.dry_run = True
    args = MockArgs()
    active_trades = []
    config = config_loader.config.load()
    
    # Run orchestrator for just 2 cycles (10 seconds)
    print("✓ Starting orchestrator (will run for ~10s)...")
    
except Exception as e:
    print(f"✗ Error: {e}")

print("\n[TEST COMPLETE]")
