"""Tests des frais, du turnover et du nombre effectif d'actifs."""
import numpy as np
import pandas as pd
import pytest

from crypto_backtest import run_backtest

TWO_COINS = {"universe": {"coins": ["fast", "slow"]}}


def test_fees_follow_the_formula(config, prices):
    """Frais = taux x somme des écarts de poids x valeur, au premier rebalancement."""
    result = run_backtest(config | TWO_COINS | {"fees_bps": 10})
    growth = prices.loc["2024-05-01"] / prices.loc["2024-04-15"]
    value = 100 * (growth["fast"] + growth["slow"]) / 2
    weight = growth["fast"] / (growth["fast"] + growth["slow"])
    traded = 2 * abs(weight - 0.5)
    trade = result.trades.loc["2024-05-01"]
    assert trade["turnover"] == pytest.approx(traded / 2)
    assert trade["fees"] == pytest.approx(0.001 * traded * value)
    assert result.track_record["2024-05-01"] == pytest.approx(value - trade["fees"])


def test_first_allocation_is_free(config):
    result = run_backtest(config | TWO_COINS | {"fees_bps": 10})
    assert result.track_record.iloc[0] == 100
    assert result.trades.index[0] == pd.Timestamp("2024-05-01")


def test_fees_only_reduce_the_performance(config):
    free = run_backtest(config | TWO_COINS)
    paid = run_backtest(config | TWO_COINS | {"fees_bps": 10})
    assert free.metrics["total_fees"] == 0
    assert paid.metrics["total_return"] < free.metrics["total_return"]
    pd.testing.assert_frame_equal(free.effective_weights, paid.effective_weights)


def test_buy_and_hold_pays_nothing(config):
    """C'est le cas de notre référence bitcoin."""
    result = run_backtest(config | {"universe": {"coins": ["fast"]}, "fees_bps": 10})
    assert result.metrics["average_turnover"] == pytest.approx(0)
    assert result.metrics["total_fees"] == pytest.approx(0)
    assert result.metrics["effective_assets"] == pytest.approx(1)


def test_effective_assets_of_an_equal_weight_portfolio(config):
    result = run_backtest(config | {"universe": {"coins": ["fast", "slow", "noisy"]}, "rebalancing": "daily"})
    assert result.metrics["effective_assets"] == pytest.approx(3)


@pytest.mark.parametrize("rebalancing", ["daily", "weekly", "monthly", "quarterly"])
def test_engine_matches_a_computation_with_weights(config, source, rebalancing):
    """Le moteur tient des quantités. On refait le calcul autrement, avec les poids et les rendements."""
    days = pd.date_range("2024-01-01", "2024-12-31")
    noise = np.random.default_rng(272).normal(0, 0.03, (len(days), 4))
    coins = ["fast", "slow", "noisy", "late"]
    prices = pd.DataFrame(100 * np.exp(noise.cumsum(axis=0)), index=days, columns=coins)
    source.save("prices", prices)
    result = run_backtest(config | {"rebalancing": rebalancing, "fees_bps": 10})

    returns = prices.pct_change()
    value, weights = 100.0, np.full(4, 0.25)
    for date in result.track_record.index[1:]:
        growth = weights @ (1 + returns.loc[date].to_numpy())
        value *= growth
        weights = weights * (1 + returns.loc[date].to_numpy()) / growth
        if date in result.target_weights.index:
            value *= 1 - 0.001 * np.abs(0.25 - weights).sum()
            weights = np.full(4, 0.25)
        assert result.track_record[date] == pytest.approx(value)
        assert result.effective_weights.loc[date, coins].tolist() == pytest.approx(weights.tolist())
