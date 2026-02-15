import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import config_loader


def test_mtf_config_defaults():
    # Force reload to ensure defaults are applied from config.yaml
    config_loader.config._loaded = False
    cfg = config_loader.config.load() or {}
    tf_cfg = config_loader.resolve_timeframes(cfg)

    assert tf_cfg["mtf_enabled"] is False
    assert tf_cfg["trend_tf"] == "H4"
    assert tf_cfg["confirm_tf"] == "H1"
    assert tf_cfg["confirm_tf_enabled"] is False
    assert tf_cfg["entry_tf"] == "M15"
