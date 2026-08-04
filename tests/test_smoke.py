"""Smoke tests: the engine must run end to end on synthetic data."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from binance_fifo_cl.dolar_sii import dolar  # noqa: E402
from binance_fifo_cl.engine import find_file, run  # noqa: E402

FIXTURES = Path(__file__).parent / 'fixtures'


def test_dolar_returns_published_value():
    import datetime as dt
    assert dolar(dt.datetime(2025, 12, 30)) == pytest.approx(911.18)


def test_dolar_forward_fills_unpublished_day():
    import datetime as dt
    # 31 Dec 2025 has no published value: last published one applies
    assert dolar(dt.datetime(2025, 12, 31)) == pytest.approx(911.18)


def test_find_file_matches_by_substring():
    path = find_file(FIXTURES, ['transacciones', 'transaction'])
    assert 'transacciones' in path.name


def test_find_file_raises_when_missing():
    with pytest.raises(FileNotFoundError):
        find_file(FIXTURES, ['does-not-exist'])


def test_engine_runs_and_produces_results(tmp_path):
    res = run(FIXTURES, tmp_path, offline=True)
    assert (tmp_path / 'results.csv').exists()
    assert (tmp_path / 'final_inventory.csv').exists()
    assert len(res) > 0
    assert {'time', 'tipo', 'coin', 'qty', 'usd', 'clp', 'note'} <= set(res.columns)


def test_fifo_gain_is_recognised(tmp_path):
    """Buy 0.05 BTC for 5000, sell for 6000: a gain must be recorded."""
    res = run(FIXTURES, tmp_path, offline=True)
    btc = res[(res.tipo == 'ENAJENACION') & (res.coin == 'BTC')]
    assert len(btc) > 0
    assert btc.usd.sum() > 0
