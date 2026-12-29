"""Tests des cas limites : prix manquants, signal de la veille, fichiers abîmés."""
import numpy as np
import pandas as pd
import pytest

from crypto_backtest import Signal, run_backtest
from crypto_backtest.exceptions import DataError, MissingDataError, RegistryError, StrategyError


def with_hole(source, prices, first_day, last_day):
    """Efface les prix de "noisy" entre deux dates et réécrit le fichier."""
    prices.loc[first_day:last_day, "noisy"] = np.nan
    (source.folder / "prices.csv").unlink()
    source.save("prices", prices)


# Prix manquants : le backtest s'arrête plutôt que d'inventer un prix

def test_held_asset_without_a_price_stops_the_backtest(config, source, prices):
    with_hole(source, prices, "2024-05-10", "2024-05-10")
    with pytest.raises(MissingDataError, match="noisy le 2024-05-10"):
        run_backtest(config)


def test_hole_of_an_asset_that_is_not_held_is_ignored(config, source, prices):
    config = config | {"strategy": {
        "selection": [{"name": "momentum", "top_n": 1, "lookback": 60}], "weighting": "equal",
    }}
    before = run_backtest(config)
    with_hole(source, prices, "2024-05-10", "2024-06-10")
    pd.testing.assert_series_equal(run_backtest(config).track_record, before.track_record)


# Signal de la veille : signal_lag = 1

def test_lagged_signal_ignores_the_closing_price_of_the_day(config, source, prices):
    """On multiplie par trois un prix du 1er mai : seule la décision prise avec la clôture du jour change."""
    config = config | {"end": "2024-05-15", "strategy": {
        "selection": [{"name": "momentum", "top_n": 1, "lookback": 30}], "weighting": "equal",
    }}
    before = {lag: run_backtest(config | {"signal_lag": lag}).target_weights for lag in (0, 1)}
    prices.loc["2024-05-01", "slow"] *= 3
    source.save("prices", prices)
    after = {lag: run_backtest(config | {"signal_lag": lag}).target_weights for lag in (0, 1)}
    assert before[0].loc["2024-05-01", "fast"] == 1 and after[0].loc["2024-05-01", "slow"] == 1
    pd.testing.assert_frame_equal(before[1], after[1])


def test_lagged_signal_cannot_buy_without_a_closing_price(config, source, prices):
    with_hole(source, prices, "2024-04-15", "2024-04-15")
    with pytest.raises(MissingDataError, match="noisy le 2024-04-15"):
        run_backtest(config | {"signal_lag": 1})


# Fichiers abîmés

@pytest.mark.parametrize("bad_value", [0, -5, np.inf, "abc"])
def test_wrong_price_is_refused(config, source, prices, bad_value):
    prices = prices.astype(object)
    prices.loc["2024-05-10", "fast"] = bad_value
    prices.to_csv(source.folder / "prices.csv")
    with pytest.raises(DataError, match="prices.csv"):
        run_backtest(config)


def test_duplicated_date_is_refused(config, source, prices):
    pd.concat([prices, prices.tail(1)]).to_csv(source.folder / "prices.csv")
    with pytest.raises(DataError, match="doublon"):
        run_backtest(config)


@pytest.mark.parametrize("content", ["", "\n", 'a,b\n1,2,3,4\n1\n"x'])
def test_unreadable_file_is_refused(config, source, content):
    (source.folder / "prices.csv").write_text(content)
    with pytest.raises(DataError, match="vide ou illisible"):
        run_backtest(config)


# Briques

def test_two_bricks_cannot_share_a_name():
    with pytest.raises(RegistryError, match="Momentum"):
        class OtherMomentum(Signal, name="momentum"):
            def score(self, data, coins):
                return data.prices[coins].iloc[-1]


def test_constant_price_is_refused_by_inverse_volatility(config, source, prices):
    prices["slow"] = 1.0  # comme un stablecoin
    source.save("prices", prices)
    with pytest.raises(StrategyError, match="volatilité nulle pour slow"):
        run_backtest(config | {"strategy": {"weighting": {"name": "inverse_volatility", "lookback": 30}}})
