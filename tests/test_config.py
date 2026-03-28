import os
import yaml
import pytest
import time
from pydantic import ValidationError
import core.config_loader as config_loader


def write_yaml(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(data, f)


def test_loader_falls_back_and_validation_raises_with_missing_fields(tmp_path):
    """If mandatory fields are missing, loader must fail-fast."""
    p = tmp_path / "cfg_missing.yaml"
    # omit 'mt5' and 'strategy'
    raw = {
        'risk': {'max_lot_cap': 1.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['XAUUSD']
    }
    write_yaml(str(p), raw)

    loader = config_loader.ConfigLoader()
    # force reload for test isolation
    loader._loaded = False

    with pytest.raises(RuntimeError):
        loader.load(path=str(p))

    # direct pydantic validation (_ConfigModel) should also raise ValidationError
    with pytest.raises(ValidationError):
        config_loader._ConfigModel(**raw)


def test_loader_handles_wrong_types_and_reports_validation_error(tmp_path):
    """If types are wrong (e.g., string for float), loader fails fast."""
    p = tmp_path / "cfg_badtype.yaml"
    raw = {
        'mt5': {'host': '127.0.0.1'},
        'risk': {'max_lot_cap': 'not_a_float', 'min_stop_points': '10', 'risk_percent': 'one'},
        'symbols': ['XAUUSD'],
        'strategy': {}
    }
    write_yaml(str(p), raw)

    loader = config_loader.ConfigLoader()
    loader._loaded = False
    with pytest.raises(RuntimeError):
        loader.load(path=str(p))

    # and pydantic validation explicitly rejects this configuration
    with pytest.raises(ValidationError):
        config_loader._ConfigModel(**raw)


def test_loader_merges_env_secrets(tmp_path, monkeypatch):
    p = tmp_path / "cfg_ok.yaml"
    raw = {
        'mt5': {'host': '127.0.0.1'},
        'risk': {'max_lot_cap': 1.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {},
        'secrets': {'MT5_LOGIN': ''}
    }
    write_yaml(str(p), raw)

    monkeypatch.setenv('MT5_LOGIN', 'ENV_LOGIN_TEST')
    loader = config_loader.ConfigLoader()
    loader._loaded = False
    data = loader.load(path=str(p))
    assert data['secrets']['MT5_LOGIN'] == 'ENV_LOGIN_TEST'


def test_risk_max_open_trades_default(tmp_path):
    p = tmp_path / "cfg_ok2.yaml"
    raw = {
        'mt5': {'host': '127.0.0.1'},
        'risk': {'max_lot_cap': 1.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {},
    }
    write_yaml(str(p), raw)
    loader = config_loader.ConfigLoader()
    loader._loaded = False
    data = loader.load(path=str(p))
    assert int(data['risk']['max_open_trades']) == 5


def test_loader_hot_reloads_when_file_changes(tmp_path):
    p = tmp_path / "cfg_reload.yaml"
    raw = {
        'mt5': {'host': '127.0.0.1'},
        'risk': {'max_lot_cap': 1.0, 'min_stop_points': 10, 'risk_percent': 1.0},
        'symbols': ['EURUSD'],
        'strategy': {'min_rr_quality_floor': 1.0},
    }
    write_yaml(str(p), raw)

    loader = config_loader.ConfigLoader()
    loader._loaded = False
    loader._resolved_path = None
    loader._mtime_ns = None

    first = loader.load(path=str(p))
    assert float(first['strategy']['min_rr_quality_floor']) == 1.0

    # Ensure filesystem timestamp and content change.
    time.sleep(0.02)
    raw['strategy']['min_rr_quality_floor'] = 0.8
    write_yaml(str(p), raw)

    second = loader.load(path=str(p))
    assert float(second['strategy']['min_rr_quality_floor']) == 0.8


def test_profile_paths_merge_over_base_config():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    profile_path = os.path.join(root, "config", "profiles", "blueprint_v2_active_fast.yaml")

    loader = config_loader.ConfigLoader()
    loader._loaded = False
    loader._resolved_path = None
    loader._mtime_ns = None

    data = loader.load(path=profile_path, force_reload=True)

    assert float(data["execution"]["be_trigger_rr"]) == 1.0
    assert int(data["execution"]["be_offset_ticks"]) == 2
    assert float(data["execution"]["trailing_start_rr"]) == 1.6
    assert float(data["execution"]["trailing_step_rr"]) == 0.5
    assert bool(data["execution"]["time_mgmt_enabled"]) is True
    assert str(data["strategy_blueprint"]["engine_version"]) == "v2_active"
