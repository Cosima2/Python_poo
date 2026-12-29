"""Tests des scénarios : leur configuration est valide, sans avoir besoin des données."""
import pytest

from crypto_backtest.config import BacktestConfig
from crypto_backtest.strategy import Strategy
from scenarios import GRAPHIQUES, SCENARIOS


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenario_is_valid(name):
    config = BacktestConfig.from_dict(SCENARIOS[name])
    strategy = Strategy.from_dict(config.strategy)
    assert strategy.lookback <= config.min_history


def test_charts_only_use_existing_scenarios():
    drawn = {name for _, names in GRAPHIQUES.values() for name in names}
    assert drawn <= set(SCENARIOS)
