"""Tests des briques : signaux, pondérations, contraintes."""
import pandas as pd
import pytest

from crypto_backtest.constraints import Constraint, MaxWeight
from crypto_backtest.data import MarketData
from crypto_backtest.exceptions import ConfigError, StrategyError
from crypto_backtest.signals import Signal
from crypto_backtest.strategy import Strategy
from crypto_backtest.weightings import Weighting

COINS = ["fast", "slow", "noisy"]


@pytest.fixture
def data(prices, market_caps) -> MarketData:
    return MarketData(prices, market_caps)


@pytest.mark.parametrize("spec, expected", [
    ({"name": "market_cap", "top_n": 2}, ["slow", "noisy"]),
    ({"name": "momentum", "top_n": 1, "lookback": 90}, ["fast"]),
    ({"name": "low_volatility", "top_n": 2, "lookback": 60}, ["fast", "slow"]),
])
def test_signal_selects_expected_coins(data, spec, expected):
    assert sorted(Signal.create(spec).select(data, COINS)) == sorted(expected)


def test_equal_weights(data):
    weights = Weighting.create("equal").weights(data, COINS)
    assert weights.tolist() == pytest.approx([1 / 3] * 3)


def test_market_cap_weights_are_proportional(data):
    weights = Weighting.create("market_cap").weights(data, COINS)
    caps = data.market_caps[COINS].iloc[-1]
    assert weights["slow"] / weights["fast"] == pytest.approx(caps["slow"] / caps["fast"])
    assert weights.sum() == pytest.approx(1)


def test_inverse_volatility_penalises_volatile_asset(data):
    volatility = data.volatility(["fast", "noisy"], 60)
    weighting = Weighting.create({"name": "inverse_volatility", "lookback": 60})
    weights = weighting.weights(data, ["fast", "noisy"])
    assert weights["fast"] / weights["noisy"] == pytest.approx(volatility["noisy"] / volatility["fast"])


def test_max_weight_redistributes_until_every_asset_is_below_the_limit():
    # l'excédent de a fait passer b à 45 %, qu'il faut plafonner à son tour
    weights = MaxWeight(0.4).apply(pd.Series({"a": 0.6, "b": 0.3, "c": 0.1}))
    assert weights.to_dict() == pytest.approx({"a": 0.4, "b": 0.4, "c": 0.2})


def test_max_weight_leaves_valid_weights_unchanged():
    weights = pd.Series({"a": 0.5, "b": 0.3, "c": 0.2})
    assert MaxWeight(0.5).apply(weights).equals(weights)


def test_max_weight_impossible_to_respect():
    with pytest.raises(StrategyError, match="impossible"):
        MaxWeight(0.3).apply(pd.Series({"a": 0.5, "b": 0.5}))


def test_selections_are_chained(data):
    """Les 2 plus grosses capis (slow, noisy), puis la moins volatile des deux."""
    strategy = Strategy.from_dict({
        "selection": [{"name": "market_cap", "top_n": 2}, {"name": "low_volatility", "top_n": 1}],
        "weighting": "equal",
    })
    assert strategy.target_weights(data, COINS).to_dict() == {"slow": 1.0}


def test_long_only_is_always_enforced(data):
    class ShortFirst(Constraint, name="short_first"):
        def apply(self, weights):
            weights.iloc[0] = -0.5
            return weights / weights.sum()

    strategy = Strategy.from_dict({"weighting": "equal", "constraints": ["short_first"]})
    with pytest.raises(StrategyError, match="poids invalides"):
        strategy.target_weights(data, COINS)


@pytest.mark.parametrize("spec", [
    {"name": "inconnu", "top_n": 3},
    {"name": "momentum", "top_n": 3, "fenetre": 90},
    {"name": "momentum", "top_n": 3, "lookback": 0},  # sans contrôle, le résultat serait faux sans erreur
])
def test_invalid_signal_is_refused(spec):
    with pytest.raises(ConfigError):
        Signal.create(spec)
