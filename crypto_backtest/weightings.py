"""Pondérations : elles répartissent le capital entre les actifs choisis."""
from abc import abstractmethod

import pandas as pd

from crypto_backtest.brick import Brick
from crypto_backtest.data import MarketData
from crypto_backtest.exceptions import StrategyError
from crypto_backtest.validators import PositiveInt


class Weighting(Brick):
    """Ramène les poids à une somme de 1. Une sous-classe n'écrit que raw_weights()."""

    registry = {}
    needs_market_cap = False
    lookback = 0

    @abstractmethod
    def raw_weights(self, data: MarketData, coins: list[str]) -> pd.Series:
        """Poids avant normalisation."""

    def weights(self, data: MarketData, coins: list[str]) -> pd.Series:
        raw = self.raw_weights(data, coins)
        return raw / raw.sum()


class EqualWeight(Weighting, name="equal"):
    """Même poids pour tous."""

    def raw_weights(self, data: MarketData, coins: list[str]) -> pd.Series:
        return pd.Series(1.0, index=coins)


class MarketCapWeight(Weighting, name="market_cap"):
    """Poids proportionnel à la market cap à la date de rebalancement."""

    needs_market_cap = True

    def raw_weights(self, data: MarketData, coins: list[str]) -> pd.Series:
        return data.market_caps[coins].iloc[-1]


class InverseVolatility(Weighting, name="inverse_volatility"):
    """Plus un actif est volatil, moins il pèse."""

    lookback = PositiveInt(minimum=2)  # il faut deux rendements pour un écart-type

    def __init__(self, lookback: int = 60) -> None:
        self.lookback = lookback

    def raw_weights(self, data: MarketData, coins: list[str]) -> pd.Series:
        volatility = data.volatility(coins, self.lookback)
        constant = volatility.index[volatility == 0].tolist()
        if constant:
            raise StrategyError(f"volatilité nulle pour {', '.join(constant)} : à retirer avec 'exclude'")
        return 1 / volatility
