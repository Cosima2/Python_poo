"""Signaux : ils notent les actifs pour choisir lesquels garder."""
from abc import abstractmethod

import pandas as pd

from crypto_backtest.brick import Brick
from crypto_backtest.data import MarketData
from crypto_backtest.validators import PositiveInt


class Signal(Brick):
    """Garde les top_n actifs les mieux notés. Une sous-classe n'écrit que score()."""

    registry = {}
    needs_market_cap = False
    lookback = 0  # nombre de jours de prix nécessaires
    top_n = PositiveInt()

    def __init__(self, top_n: int) -> None:
        self.top_n = top_n

    @abstractmethod
    def score(self, data: MarketData, coins: list[str]) -> pd.Series:
        """Note de chaque actif, la plus haute est la meilleure."""

    def select(self, data: MarketData, coins: list[str]) -> list[str]:
        return self.score(data, coins).nlargest(self.top_n).index.tolist()


class MarketCap(Signal, name="market_cap"):
    """Les plus grosses capitalisations à la date de rebalancement."""

    needs_market_cap = True

    def score(self, data: MarketData, coins: list[str]) -> pd.Series:
        return data.market_caps[coins].iloc[-1]


class Momentum(Signal, name="momentum"):
    """Les meilleures performances sur les derniers jours."""

    lookback = PositiveInt()

    def __init__(self, top_n: int, lookback: int = 90) -> None:
        super().__init__(top_n)
        self.lookback = lookback

    def score(self, data: MarketData, coins: list[str]) -> pd.Series:
        prices = data.prices[coins]
        return prices.iloc[-1] / prices.iloc[-1 - self.lookback] - 1


class LowVolatility(Signal, name="low_volatility"):
    """Les volatilités les plus faibles sur les derniers jours."""

    lookback = PositiveInt(minimum=2)  # il faut deux rendements pour un écart-type

    def __init__(self, top_n: int, lookback: int = 60) -> None:
        super().__init__(top_n)
        self.lookback = lookback

    def score(self, data: MarketData, coins: list[str]) -> pd.Series:
        return -data.volatility(coins, self.lookback)
