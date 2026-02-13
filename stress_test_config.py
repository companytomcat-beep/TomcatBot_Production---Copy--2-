"""Stress Test: Config Corruption Resilience"""
import os
import sys
import shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import config_loader

print("[TEST] Original config load...")
try:
    cfg = config_loader.config.load()
    print(f"✓ Config loaded: {len(cfg)} keys")
    print(f"  - Symbols: {len(cfg.get('symbols', []))} items")
    print(f"  - Secrets: {len(cfg.get('secrets', {}))} items")
except Exception as e:
    print(f"✗ Error: {e}")

# Test with corrupted config
print("\n[TEST] Backup original and replace with corrupted...")
shutil.copy("config/config.yaml", "config/config_backup.yaml")
shutil.copy("config/config_corrupted.yaml", "config/config.yaml")

# Reset singleton to force reload
config_loader.ConfigLoader._instance = None

print("[TEST] Load corrupted config...")
try:
    cfg = config_loader.config.load()
    print(f"✓ Corrupted config handled gracefully: {len(cfg)} keys")
    if cfg:
        print(f"  - Symbols: {len(cfg.get('symbols', []))} items")
except Exception as e:
    print(f"✗ CRASH on corrupted config: {e}")

# Restore
print("\n[TEST] Restoring original config...")
shutil.copy("config/config_backup.yaml", "config/config.yaml")
config_loader.ConfigLoader._instance = None
cfg = config_loader.config.load()
print(f"✓ Original restored: {len(cfg)} keys")
