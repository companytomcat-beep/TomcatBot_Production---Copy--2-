import yaml
import pytest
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
        'strategy': {'atr_window': 14, 'swing_window': 5, 'session_times': {}}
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
        'strategy': {'atr_window': 14, 'swing_window': 5, 'session_times': {}},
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
        'strategy': {'atr_window': 14, 'swing_window': 5, 'session_times': {}},
    }
    write_yaml(str(p), raw)
    loader = config_loader.ConfigLoader()
    loader._loaded = False
    data = loader.load(path=str(p))
    assert int(data['risk']['max_open_trades']) == 5
