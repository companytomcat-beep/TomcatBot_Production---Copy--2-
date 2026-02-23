import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.parameter_sweep_scoring_v2 import _parse_list, iter_combos


def test_parse_list_defaults_when_empty():
    assert _parse_list("", int, [1, 2, 3]) == [1, 2, 3]
    assert _parse_list(None, float, [0.1, 0.2]) == [0.1, 0.2]


def test_parse_list_parses_csv():
    assert _parse_list("40,50,60", int, [1]) == [40, 50, 60]
    out = _parse_list("0.4, 0.6 ,0.8", float, [0.1])
    assert out == [0.4, 0.6, 0.8]


def test_iter_combos_respects_custom_grids():
    combos = list(
        iter_combos(
            min_quality_grid=[50],
            min_confidence_grid=[0.5, 0.7],
            min_rank_margin_grid=[0, 5],
            top_n_grid=[1],
        )
    )
    assert len(combos) == 4
    assert {c.min_quality for c in combos} == {50}
    assert {c.top_n for c in combos} == {1}
