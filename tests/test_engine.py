"""Tests du moteur, de la configuration et du résultat."""
import json
import math

import pandas as pd
import pytest

from crypto_backtest import Signal, run_backtest
from crypto_backtest.exceptions import ConfigError, MarketCapWindowError, StrategyError
from crypto_backtest.result import compute_metrics


def test_single_asset_follows_its_price(config, prices):
    result = run_backtest(config | {"universe": {"coins": ["noisy"]}, "initial_value": 1000})
    expected = prices.loc["2024-04-15":, "noisy"]
    expected = 1000 * expected / expected.iloc[0]
    assert result.track_record.tolist() == pytest.approx(expected.tolist())


def test_weights_drift_then_come_back_to_target(config, prices):
    result = run_backtest(config | {"universe": {"coins": ["fast", "slow"]}})
    weights = result.effective_weights
    # veille du rebalancement : l'actif qui monte le plus a pris du poids
    growth = prices.loc["2024-05-31"] / prices.loc["2024-05-01"]
    expected = growth["fast"] / (growth["fast"] + growth["slow"])
    assert weights.loc["2024-05-31", "fast"] == pytest.approx(expected)
    # jour du rebalancement : retour aux poids cibles
    assert weights.loc["2024-06-01"].tolist() == pytest.approx([0.5, 0.5])
    assert weights.sum(axis=1).tolist() == pytest.approx([1.0] * len(weights))


def test_changing_the_future_does_not_change_the_past(config, source, prices):
    config = config | {"strategy": {
        "selection": [{"name": "momentum", "top_n": 2, "lookback": 60}],
        "weighting": {"name": "inverse_volatility", "lookback": 30},
    }}
    before = run_backtest(config)
    prices.loc["2024-09-02":] *= 3
    source.save("prices", prices)
    after = run_backtest(config)
    pd.testing.assert_series_equal(before.track_record[:"2024-09-01"], after.track_record[:"2024-09-01"])
    pd.testing.assert_frame_equal(before.target_weights[:"2024-09-01"], after.target_weights[:"2024-09-01"])


def test_new_asset_enters_after_min_history(config):
    """Coté le 1er avril, 60 jours d'historique le 31 mai, donc présent au rebalancement de juin."""
    weights = run_backtest(config).target_weights["late"]
    assert weights["2024-05-01"] == 0
    assert weights["2024-06-01"] == pytest.approx(0.25)


def test_market_cap_before_available_history_is_refused(config, source, market_caps):
    (source.folder / "market_caps.csv").unlink()
    source.save("market_caps", market_caps.loc["2024-05-01":])
    with pytest.raises(MarketCapWindowError) as excinfo:
        run_backtest(config | {"strategy": {"weighting": "market_cap"}})
    assert excinfo.value.available_from == pd.Timestamp("2024-05-01")


def test_market_caps_are_not_loaded_when_useless(config, source):
    (source.folder / "market_caps.csv").unlink()
    assert run_backtest(config).track_record.iloc[0] == 100


def test_no_eligible_asset(config):
    with pytest.raises(StrategyError, match="aucun actif"):
        run_backtest(config | {"start": "2024-01-15"})


def test_new_brick_is_only_a_new_class(config):
    class Cheapest(Signal, name="cheapest"):
        def score(self, data, coins):
            return -data.prices[coins].iloc[-1]

    config = config | {"strategy": {"selection": [{"name": "cheapest", "top_n": 1}], "weighting": "equal"}}
    result = run_backtest(config)
    assert result.target_weights.loc["2024-06-01", "late"] == 1


@pytest.mark.parametrize("change", [
    {"start": "2025-01-01"},  # après la fin
    {"rebalancing": "chaque lundi"},
    {"fees_bps": -1},
    {"cle_inconnue": 1},
    {"universe": {"coins": ["fast"], "theme": "defi"}},
    {"universe": {"coins": ["fast", "slow"], "exclude": "breakfast"}},  # un texte au lieu d'une liste
    {"strategy": {"selection": []}},  # pas de pondération
    {"strategy": {"weighting": {"name": "inverse_volatility", "lookback": 200}}},  # plus que min_history
])
def test_invalid_config_is_refused(config, change):
    with pytest.raises(ConfigError):
        run_backtest(config | change)


def test_metrics():
    track_record = pd.Series([100, 120, 90, 110], index=pd.date_range("2024-01-01", periods=4))
    metrics = compute_metrics(track_record, risk_free_rate=0.02)
    annual_return = 1.1 ** (365 / 3) - 1
    returns = pd.Series([0.2, -0.25, 110 / 90 - 1])
    annual_volatility = returns.std() * 365 ** 0.5
    assert metrics["total_return"] == pytest.approx(0.10)
    assert metrics["annual_return"] == pytest.approx(annual_return)
    assert metrics["annual_volatility"] == pytest.approx(annual_volatility)
    assert metrics["sharpe_ratio"] == pytest.approx((returns.mean() * 365 - 0.02) / annual_volatility)
    assert metrics["max_drawdown"] == pytest.approx(90 / 120 - 1)


def test_sharpe_can_be_positive_when_the_portfolio_loses_money():
    """+50 % puis -40 % : la moyenne des rendements est positive, mais on a perdu 10 %."""
    track_record = pd.Series([100, 150, 90], index=pd.date_range("2024-01-01", periods=3))
    metrics = compute_metrics(track_record)
    assert metrics["total_return"] == pytest.approx(-0.10)
    assert metrics["sharpe_ratio"] > 0


@pytest.mark.parametrize("risk_free_rate", [0.0, 0.03])
def test_sharpe_is_undefined_when_the_value_is_constant(risk_free_rate):
    track_record = pd.Series([100.0] * 5, index=pd.date_range("2024-01-01", periods=5))
    assert math.isnan(compute_metrics(track_record, risk_free_rate)["sharpe_ratio"])


def test_exported_config_gives_the_same_result(config, tmp_path):
    result = run_backtest(config | {"fees_bps": 10, "rebalancing": "weekly"})
    result.to_csv(tmp_path / "sortie")
    exported = json.loads((tmp_path / "sortie" / "config.json").read_text(encoding="utf-8"))
    pd.testing.assert_series_equal(run_backtest(exported).track_record, result.track_record)


def test_result_can_be_exported_and_displayed(config, tmp_path):
    result = run_backtest(config)
    result.to_csv(tmp_path / "sortie")
    files = sorted(path.name for path in (tmp_path / "sortie").iterdir())
    assert files == ["config.json", "effective_weights.csv", "metrics.csv",
                     "target_weights.csv", "track_record.csv", "trades.csv"]
    reloaded = pd.read_csv(tmp_path / "sortie" / "track_record.csv", index_col="date", parse_dates=True)
    assert reloaded["track_record"].tolist() == pytest.approx(result.track_record.tolist())
    assert "Ratio de Sharpe" in str(result)
