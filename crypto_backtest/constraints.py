"""Contraintes : elles corrigent les poids après la pondération."""
from abc import abstractmethod

import pandas as pd

from crypto_backtest.brick import Brick
from crypto_backtest.exceptions import StrategyError
from crypto_backtest.validators import Fraction


class Constraint(Brick):
    """Transforme des poids en poids qui respectent une règle."""

    registry = {}

    @abstractmethod
    def apply(self, weights: pd.Series) -> pd.Series:
        """Poids corrigés, toujours positifs et de somme 1."""


class MaxWeight(Constraint, name="max_weight"):
    """Plafonne chaque actif et redistribue l'excédent aux autres, au prorata."""

    limit = Fraction()

    def __init__(self, limit: float) -> None:
        self.limit = limit

    def apply(self, weights: pd.Series) -> pd.Series:
        if self.limit * len(weights) < 1 - 1e-9:
            raise StrategyError(f"poids maximal de {self.limit:.0%} impossible avec {len(weights)} actifs")

        weights = weights.copy()
        capped = pd.Series(False, index=weights.index)
        # redistribuer peut faire dépasser un autre actif, donc on recommence
        while (weights > self.limit + 1e-9).any():
            capped |= weights > self.limit
            free = weights[~capped]
            weights[capped] = self.limit
            weights[~capped] = free / free.sum() * (1 - self.limit * capped.sum())
        return weights
